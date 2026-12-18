"""Exercise Telegram handlers with real persistence and mocked Telegram I/O."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from app import auth, bot, service
from app.categorization import RULES
from app.db import Base
from app.models import Category, LoginCredential, User
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from telegram import ForceReply, MenuButtonCommands, MenuButtonWebApp, MessageEntity

PASSWORD = "correct horse battery staple"
TEST_SALT = bytes(16)
TEST_HASH = auth.password_hash(PASSWORD, TEST_SALT)


@pytest.fixture
def worker(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'bot.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions() as db:
        db.add_all(
            Category(name=name, name_key=name.casefold(), icon=icon, color=color)
            for name, icon, color, *_ in RULES
        )
        for telegram_id in (101, 202):
            user = User(telegram_id=telegram_id, bot_signed_out=False)
            db.add(user)
            db.flush()
            db.add(
                LoginCredential(
                    user_id=user.id,
                    username=f"reader{telegram_id}",
                    salt=TEST_SALT,
                    password_hash=TEST_HASH,
                )
            )
        db.commit()
    monkeypatch.setattr(bot, "SessionLocal", sessions)
    monkeypatch.setattr(bot, "fetch_metadata", lambda url: bot.PageMetadata())
    monkeypatch.setattr(bot.bot_video, "fetch_metadata", lambda url: bot.PageMetadata())

    def unavailable(url):
        raise bot.bot_video.video_reader.VideoUnavailable("Media unavailable.")

    monkeypatch.setattr(bot.bot_video.video_reader, "read_video", unavailable)
    yield sessions
    engine.dispose()


def deliver(
    text="",
    *,
    user=101,
    chat="private",
    callback=None,
    caption=False,
    entities=(),
    context=None,
    video=None,
    reply_to=None,
    reply_markup=None,
):
    message = SimpleNamespace(
        text=None if caption else text,
        caption=text if caption else None,
        entities=() if caption else entities,
        caption_entities=entities if caption else (),
        reply_text=AsyncMock(return_value=SimpleNamespace(message_id=55)),
        video=video,
        reply_to_message=reply_to,
        reply_markup=reply_markup,
    )
    query = (
        None
        if callback is None
        else SimpleNamespace(data=callback, answer=AsyncMock(), edit_message_text=AsyncMock())
    )
    update = SimpleNamespace(
        effective_message=message,
        callback_query=query,
        effective_user=SimpleNamespace(id=user, first_name="Ada", username=None),
        effective_chat=SimpleNamespace(type=chat, id=user),
    )
    context = context or SimpleNamespace(bot_data={}, bot=SimpleNamespace(id=405))

    async def run():
        tasks = []
        context.application = SimpleNamespace(
            create_task=lambda coro: tasks.append(asyncio.create_task(coro))
        )
        await bot.handle(update, context)
        await asyncio.gather(*tasks)

    asyncio.run(run())
    return (
        query.edit_message_text if query and query.edit_message_text.await_count else message.reply_text
    )


def test_reanalyze_creates_and_reuses_subfolder(worker, monkeypatch):
    monkeypatch.setenv("SUBFOLDER_MODEL", "")
    monkeypatch.setattr(service, "fetch_metadata", lambda _: bot.PageMetadata("Nano Banana 教程"))
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        parent = next(c for c in service.list_categories(db, uid) if c["name"] == "Programming")
        items = [
            service.create_bookmark(db, uid, f"https://example.org/{i}", title="Demo", category_id=parent["id"])[0]
            for i in range(2)
        ]
    for item in items:
        response = deliver(callback=f"reanalyze:{item['id']}")
        assert "Saved under Programming / Image Generation" in response.await_args.args[0]
    deliver(callback=f"reanalyze:{items[0]['id']}")
    with worker() as db:
        children = [c for c in service.list_categories(db, uid) if c["name"].startswith("Programming / ")]
        assert len(children) == 1
        for item in items:
            assert service.get_bookmark(db, uid, item["id"])["category_id"] == children[0]["id"]


@pytest.mark.parametrize("topic", ["Bird Watching", "NONE", "Bad / Path"])
def test_reanalyze_local_model(worker, monkeypatch, topic):
    monkeypatch.setenv("SUBFOLDER_MODEL", "local-model")
    monkeypatch.setattr(service, "fetch_metadata", lambda _: bot.PageMetadata("Identifying sparrows"))
    connection = Mock()
    response = connection.getresponse.return_value
    response.status = 200
    response.read.return_value = json.dumps({"response": json.dumps({"topic": topic})})
    monkeypatch.setattr(bot.video_translation.http.client, "HTTPConnection", Mock(return_value=connection))
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        parent = service.create_category(db, uid, "Outdoors")
        item, _ = service.create_bookmark(db, uid, "https://example.org/bird", title="Bird",
                                          category_id=parent["id"])
    deliver(callback=f"reanalyze:{item['id']}")
    connection.request.assert_called_once()
    with worker() as db:
        folder_id = service.get_bookmark(db, uid, item["id"])["category_id"]
        folder = next(c for c in service.list_categories(db, uid) if c["id"] == folder_id)
        assert folder["name"] == ("Outdoors / Bird Watching" if topic == "Bird Watching" else "Outdoors")


def test_library_browses_folders_one_level_at_a_time(worker):
    with worker() as db:
        owner = service.get_or_create_user(db, 101).id
        coding = service.create_category(db, owner, "IT / Coding")
        design = service.create_category(db, owner, "IT / Design")
        for index in range(3):
            service.create_bookmark(
                db,
                owner,
                f"https://example.org/coding/{index}",
                title=f"Coding video {index}",
                category_id=coding["id"],
            )
        service.create_bookmark(
            db,
            owner,
            "https://example.org/design",
            title="Design video",
            category_id=design["id"],
        )
        service.create_bookmark(
            db,
            owner,
            "https://www.facebook.com/reel/123",
            title="Facebook clip",
            category_id=coding["id"],
        )

    def buttons(reply):
        return {
            button.text: button.callback_data
            for row in reply.await_args.kwargs["reply_markup"].inline_keyboard
            for button in row
        }

    root = deliver("/categories")
    assert {"📁 Facebook", "📁 example.org"} <= buttons(root).keys()
    main = deliver(callback=buttons(root)["Back to main menu"])
    assert "Welcome to Smart Bookmark!" in main.await_args.args[0]
    assert {"My Bookmarks", "Categories"} <= buttons(main).keys()
    assert "📁 IT" not in buttons(root)
    assert "📁 Coding" not in buttons(root)
    site = deliver(callback=buttons(root)["📁 example.org"])
    parent = deliver(callback=buttons(site)["📁 IT"])
    assert {"📁 Coding", "📁 Design"} <= buttons(parent).keys()
    assert "Coding video" not in parent.await_args.args[0]
    coding_action = buttons(parent)["📁 Coding"]
    leaf = deliver(callback=coding_action)
    assert leaf.await_args.args[0].count("Coding video") == 3
    assert "Coding video 2</a>\n\n2. " in leaf.await_args.args[0]
    assert "Design video" not in leaf.await_args.args[0]
    assert "Facebook clip" not in leaf.await_args.args[0]
    assert "📁 Design" in buttons(deliver(callback=buttons(leaf)["Back"]))
    assert "unavailable" in deliver(user=202, callback=coding_action).await_args.args[0]
    assert "Created folder" in deliver("/newfolder IT/Testing").await_args.args[0]
    topics = deliver(callback=buttons(root)["All topics"])
    assert "📁 Testing" in buttons(deliver(callback=buttons(topics)["📁 IT"]))
    assert (
        "All bookmarks (5)"
        in deliver(callback=buttons(leaf)["Back to all bookmarks"]).await_args.args[0]
    )
    root_prompt = deliver(callback=buttons(root)["Create folder"]).await_args
    assert root_prompt.args[0] == bot.bot_library.FOLDER_PROMPT
    prompt = deliver(callback=buttons(parent)["New subfolder"]).await_args
    assert isinstance(prompt.kwargs["reply_markup"], ForceReply)
    reply_to = SimpleNamespace(text=prompt.args[0], from_user=SimpleNamespace(id=405))
    assert "Created folder IT / Tutorials." in deliver("Tutorials", reply_to=reply_to).await_args.args[0]
    refreshed = deliver(callback=buttons(topics)["📁 IT"])
    assert "📁 Tutorials" in buttons(refreshed)
    child = deliver(callback=buttons(refreshed)["📁 Tutorials"])
    nested = deliver(callback=buttons(child)["New subfolder"]).await_args
    assert nested.args[0].endswith("IT / Tutorials")


def test_all_bookmarks_includes_older_links_on_later_pages(worker):
    with worker() as db:
        owner = service.get_or_create_user(db, 101).id
        for index in range(11):
            service.create_bookmark(
                db, owner, f"https://example.org/{index}?test=1&more=2", title=f"Link {index}"
            )
    first = deliver("/bookmarks").await_args
    assert "All bookmarks (11)" in first.args[0]
    assert "Link 10" in first.args[0] and "Link 0" not in first.args[0]
    back = first.kwargs["reply_markup"].inline_keyboard[-1][0]
    assert back.text == "Back to categories"
    assert "Browse by source" in deliver(callback=back.callback_data).await_args.args[0]
    next_page = next(
        button.callback_data
        for row in first.kwargs["reply_markup"].inline_keyboard
        for button in row
        if button.text == "Next"
    )
    second = deliver(callback=next_page).await_args.args[0]
    assert "Link 0" in second and "Link 10" not in second
    assert "https://example.org/0?test=1&amp;more=2" in second


def test_library_shows_saved_names_with_space_between_entries(worker):
    with worker() as db:
        owner = service.get_or_create_user(db, 101).id
        service.create_bookmark(db, owner, "https://www.facebook.com/reel/123", title="www.facebook.com")
        service.create_bookmark(
            db,
            owner,
            "https://example.org/clip",
            title="Saved name & topic\nSecond line\nThird line\nFourth",
        )

    text = deliver("/bookmarks").await_args.args[0]
    assert "Saved name &amp; topic\nSecond line\nThird line</a>\n\n2. " in text
    assert ">Facebook Video</a>" in text
    assert "Fourth" not in text


def test_save_suggestions_duplicate_and_ownership(worker):
    assert "Welcome" in deliver("/start").await_args.args[0]
    result = deliver("https://github.com")
    assert "Saved under Programming" in result.await_args.args[0]
    choice = result.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
    assert choice.text == "Choose folder"
    assert "already in your bookmarks" in deliver("https://github.com/").await_args.args[0]
    assert "unavailable" in deliver(user=202, callback=choice.callback_data).await_args.args[0]
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        items, count = service.list_bookmarks(db, uid)
        assert count == 1 and items[0]["category_id"] is not None
    picker = deliver(callback=choice.callback_data)
    assert "Choose a folder" in picker.await_args.args[0]
    unset = picker.await_args.kwargs["reply_markup"].inline_keyboard[-1][0]
    assert "Saved under Uncategorized" in deliver(callback=unset.callback_data).await_args.args[0]
    assert "already in your bookmarks" in deliver("https://github.com").await_args.args[0]
    with worker() as db:
        items, _ = service.list_bookmarks(db, uid)
        assert items[0]["category_id"] is None
    assert "github" in deliver("/search github").await_args.args[0].lower()
    assert "1 bookmarks" in deliver("/stats").await_args.args[0]


def test_create_subfolder_from_bookmark_and_categories(worker):
    def buttons(reply):
        return {b.text: b.callback_data for row in reply.await_args.kwargs["reply_markup"].inline_keyboard
                for b in row}

    def choose_parent(reply, parent):
        action = buttons(reply)["Create subfolder"]
        page = buttons(deliver(callback=action))
        for part in parent.split(" / "):
            while f"📁 {part}" not in page:
                page = buttons(deliver(callback=page["More folders"]))
            previous = page
            page = buttons(deliver(callback=page[f"📁 {part}"]))
            assert buttons(deliver(callback=page["Back"])) == previous
        return deliver(callback=page["Confirm new subfolder here"]).await_args

    saved = deliver("https://github.com")
    action = buttons(saved)["Create subfolder"]
    assert "unavailable" in deliver(user=202, callback=action).await_args.args[0]
    prompt = choose_parent(saved, "Programming")
    assert isinstance(prompt.kwargs["reply_markup"], ForceReply)
    assert "Inside Programming" in prompt.args[0]
    reply = SimpleNamespace(text=prompt.args[0], from_user=SimpleNamespace(id=405))
    returned = deliver("/back", reply_to=reply)
    assert "Confirm new subfolder here" in buttons(returned)
    assert "📁 Programming" in returned.await_args.args[0]
    retry = deliver("AI/Tools", reply_to=reply).await_args
    assert "Inside Programming" in retry.args[0]
    reply.text = retry.args[0]
    assert "Saved under Programming / AI Tools" in deliver("AI Tools", reply_to=reply).await_args.args[0]
    assert "already in use" in deliver("AI Tools", reply_to=reply).await_args.args[0]
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        for i in range(13):
            service.create_category(db, uid, f"Example {i}")
    reply.text = choose_parent(deliver("/categories"), "Programming / AI Tools").args[0]
    assert "Created folder Programming / AI Tools / Images" in deliver("Images", reply_to=reply).await_args.args[0]
    with worker() as db:
        categories = {c["id"]: c["name"] for c in service.list_categories(db, uid)}
        item = service.list_bookmarks(db, uid)[0][0]
        assert categories[item["category_id"]] == "Programming / AI Tools"


def test_folder_picker_opens_one_level_before_confirming(worker):
    def buttons(reply):
        return {b.text: b.callback_data for row in reply.await_args.kwargs["reply_markup"].inline_keyboard
                for b in row}

    saved = deliver("https://github.com")
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        item = service.list_bookmarks(db, uid)[0][0]
        service.create_category(db, uid, "Information Technology")
        leaf = service.create_category(db, uid, "Information Technology / Artificial Intelligence / Tools")
    for label in ("Create subfolder", "Choose folder"):
        root = buttons(deliver(callback=buttons(saved)[label]))
        assert "Create subfolder" in buttons(deliver(callback=root["Back"]))
        while "📁 Information Technology" not in root:
            root = buttons(deliver(callback=root["More folders"]))
        # A separate top-level Artificial Intelligence category is seeded by default.
        assert not any(" / " in name for name in root)
        parent = buttons(deliver(callback=root["📁 Information Technology"]))
        assert "📁 Artificial Intelligence" in parent and "📁 Tools" not in parent
        assert parent["📁 Artificial Intelligence"] != root.get("📁 Artificial Intelligence")
        assert "Confirm new subfolder here" in parent
        child = buttons(deliver(callback=parent["📁 Artificial Intelligence"]))
        assert buttons(deliver(callback=child["Back"])) == parent
        end = buttons(deliver(callback=child["📁 Tools"]))
        assert "Confirm new subfolder here" in end and "Back" in end
        assert ("Confirm save here" in end) == (label == "Choose folder")
    with worker() as db:
        assert service.get_bookmark(db, uid, item["id"])["category_id"] == item["category_id"]
    deliver(callback=end["Confirm save here"])
    with worker() as db:
        assert service.get_bookmark(db, uid, item["id"])["category_id"] == leaf["id"]


def test_regular_link_picker_creates_folder_and_files_the_link(worker):
    def select(reply, label):
        return next(
            button.callback_data
            for row in reply.await_args.kwargs["reply_markup"].inline_keyboard
            for button in row
            if button.text == label
        )

    capture = deliver("https://github.com/example/work")
    picker = deliver(callback=select(capture, "Choose folder"))
    picker = deliver(callback=select(picker, "More folders"))
    create_folder = select(picker, "Create folder")
    assert "unavailable" in deliver(callback=create_folder, user=202).await_args.args[0]
    prompt = deliver(callback=create_folder).await_args
    assert isinstance(prompt.kwargs["reply_markup"], ForceReply)
    reply = SimpleNamespace(text=prompt.args[0], from_user=SimpleNamespace(id=405))
    assert "unavailable" in deliver("Private work", user=202, reply_to=reply).await_args.args[0]
    retry = deliver("Work//Projects", reply_to=reply).await_args
    assert bot.bot_library.FOLDER_NAME_ERROR in retry.args[0]
    assert isinstance(retry.kwargs["reply_markup"], ForceReply)
    reply.text = retry.args[0]
    retry = deliver("Programming", reply_to=reply).await_args
    assert "already in use" in retry.args[0]
    assert isinstance(retry.kwargs["reply_markup"], ForceReply)
    reply.text = retry.args[0]
    assert "Saved under Work / Projects" in deliver("Work/Projects", reply_to=reply).await_args.args[0]
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        [item], count = service.list_bookmarks(db, uid)
        assert count == 1 and item["url"] == "https://github.com/example/work"
        folder = next(folder for folder in service.list_categories(db, uid) if folder["name"] == "Work / Projects")
        assert item["category_id"] == folder["id"]


def test_batch_entity_and_limits(worker):
    message = " ".join(f"https://example.org/{i}" for i in range(23))
    saved = deliver(message, caption=True)
    assert "20 saved" in saved.await_args.args[0]
    entry = saved.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
    assert "Choose a folder" in deliver(callback=entry.callback_data).await_args.args[0]
    entity = SimpleNamespace(type=MessageEntity.TEXT_LINK, url="https://figma.com/design")
    assert (
        "Saved under Design"
        in deliver("a forwarded design", caption=True, entities=(entity,)).await_args.args[0]
    )
    assert "valid HTTP" in deliver("plain text").await_args.args[0]
    assert "valid HTTP" in deliver("https://user:pass@example.com").await_args.args[0]


def test_batch_files_from_page_content_and_prompts_for_opaque_link(worker, monkeypatch):
    article = "https://example.org/articles/123"
    share = "https://www.facebook.com/share/v/example/?mibextid=abc"

    def metadata(url):
        if url == article:
            return bot.PageMetadata("Python programming guide", "Learn Python software development")
        return bot.PageMetadata("Facebook video", "Watch this video on Facebook")

    monkeypatch.setattr(bot, "fetch_metadata", metadata)
    result = deliver(f"{article}\n{share}")
    acknowledgment = result.await_args_list[0].args[0]
    assert "Python programming guide" in acknowledgment and "Programming" in acknowledgment
    assert "Facebook" in acknowledgment
    assert "No video summary available" in result.await_args.args[0]
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        items, _ = service.list_bookmarks(db, uid)
        by_url = {item["url"]: item for item in items}
        assert by_url[article]["category_id"] is not None
        assert by_url[article]["description"] == "Learn Python software development"
        assert by_url[share]["category_id"] is None
    reply = deliver(share + "&other=1")
    assert "Suggested folder:" in reply.await_args.args[0]


def test_ambiguous_page_preserves_category_choice(worker, monkeypatch):
    monkeypatch.setattr(
        bot,
        "fetch_metadata",
        lambda url: bot.PageMetadata("Programming and design", "Programming and design"),
    )
    result = deliver("https://example.org/opaque")
    assert "Choose a folder or leave it unsorted." in result.await_args.args[0]
    labels = [row[0].text for row in result.await_args.kwargs["reply_markup"].inline_keyboard]
    assert {"Programming", "Design"}.issubset(labels)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.facebook.com/share/v/tutorial/",
        "https://www.tiktok.com/@demo/video/10000000001",
        "https://www.instagram.com/reel/tutorial/",
    ],
)
def test_video_topic_requires_acceptance(worker, monkeypatch, url):
    monkeypatch.setattr(
        bot.bot_video.video_reader, "read_video", lambda _: "On-screen text: Python coding tutorial"
    )
    response = deliver(url)
    assert "Link saved" in response.await_args_list[0].args[0]
    assert "Information Technology / Coding" in response.await_args.args[0]
    assert "Auto tags: #Python, #Coding, #Tutorial" in response.await_args.args[0]
    accept = response.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
    assert "unavailable" in deliver(user=202, callback=accept).await_args.args[0]
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        item = service.list_bookmarks(db, uid)[0][0]
        assert item["category_id"] is None
        assert not item["description"]
        assert {t["name"] for t in item["tags"]} == {"Python", "Coding", "Tutorial"}
    assert "Filed under Information Technology / Coding" in deliver(callback=accept).await_args.args[0]
    with worker() as db:
        item = service.get_bookmark(db, uid, item["id"])
        assert item["category_id"] and "Python coding tutorial" in item["description"]
    assert "unavailable" in deliver(callback=accept).await_args.args[0]


def test_translated_video_review_uses_english_for_topic_and_tags(worker, monkeypatch):
    monkeypatch.setenv("VIDEO_TRANSLATION_MODEL", "local-model")
    monkeypatch.setattr(bot.bot_video.video_reader, "read_video", lambda _: "Aprende a programar en Python")

    connection = Mock()
    response = connection.getresponse.return_value
    response.status = 200
    response.read.return_value = json.dumps({"response": json.dumps({"summary": "Python coding tutorial"})})
    connect = Mock(return_value=connection)
    monkeypatch.setattr(bot.video_translation.http.client, "HTTPConnection", connect)
    response = deliver("https://www.instagram.com/reel/tutorial/")
    text = response.await_args.args[0]
    connect.assert_called_once_with("127.0.0.1", 11434, timeout=25)
    payload = json.loads(connection.request.call_args.args[2])
    assert json.loads(payload["prompt"]) == {"summary": "Aprende a programar en Python"}
    assert "English analysis" in text and "Python coding tutorial" in text
    assert bot.bot_video.CODING in text and "#Python" in text
    assert response.await_args.kwargs["reply_markup"].inline_keyboard[0][0].text == "Accept folder"


def test_youtube_translates_for_analysis_only(worker, monkeypatch):
    monkeypatch.setenv("VIDEO_TRANSLATION_MODEL", "local-model")
    title = "Aprende a programar"
    monkeypatch.setattr(bot, "fetch_metadata", lambda _: bot.PageMetadata(title))
    monkeypatch.setattr(bot.video_translation, "english", lambda **fields: {"title": "Coding tutorial"})
    deliver("https://youtu.be/kqtD5dpn9C8")
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        item = service.list_bookmarks(db, uid)[0][0]
        assert item["title"] == title
        assert "Coding" in {t["name"] for t in item["tags"]}


def test_translation_timeout_preserves_video_review(worker, monkeypatch):
    monkeypatch.setenv("VIDEO_TRANSLATION_MODEL", "local-model")
    monkeypatch.setattr(bot.bot_video.video_reader, "read_video", lambda _: "Python coding")

    def timeout(*args, **kwargs):
        raise TimeoutError("unavailable")

    monkeypatch.setattr(bot.video_translation.http.client.HTTPConnection, "request", timeout)
    text = deliver("https://www.instagram.com/reel/tutorial/").await_args.args[0]
    assert "translation unavailable" in text and bot.bot_video.CODING in text


def test_video_folder_picker_can_create_or_return_to_original_suggestion(worker):
    def buttons(reply):
        return {
            button.text: button.callback_data
            for row in reply.await_args.kwargs["reply_markup"].inline_keyboard
            for button in row
        }

    proposal = deliver("https://www.facebook.com/reel/123456/")
    picker = deliver(callback=buttons(proposal)["Change folder"])
    coding = deliver(callback=buttons(picker)[bot.bot_video.CODING])
    assert "File this video under" in coding.await_args.args[0]
    picker = deliver(callback=buttons(coding)["Back to all folders"])
    assert "Original suggestion: Videos / Other" in picker.await_args.args[0]
    assert buttons(picker)["Original suggestion"] == buttons(proposal)["Accept folder"]
    prompt = deliver(callback=buttons(picker)["Create folder"]).await_args
    assert isinstance(prompt.kwargs["reply_markup"], ForceReply)
    reply = SimpleNamespace(text=prompt.args[0], from_user=SimpleNamespace(id=405))
    assert "unavailable" in deliver("Private folder", user=202, reply_to=reply).await_args.args[0]
    retry = deliver("Tutorials//Python", reply_to=reply).await_args
    assert bot.bot_library.FOLDER_NAME_ERROR in retry.args[0]
    assert isinstance(retry.kwargs["reply_markup"], ForceReply)
    reply.text = retry.args[0]
    chosen = deliver("Tutorials / Python", reply_to=reply)
    assert "File this video under Tutorials / Python?" in chosen.await_args.args[0]
    assert (
        "Filed under Tutorials / Python"
        in deliver(callback=buttons(chosen)["Accept folder"]).await_args.args[0]
    )
    assert "unavailable" in deliver("Another folder", reply_to=reply).await_args.args[0]


def test_review_completion_shows_next_topic_for_same_owner(worker, monkeypatch):
    first = "https://www.tiktok.com/@demo/video/10000000001"
    second = "https://www.instagram.com/reel/second/"
    other = "https://www.facebook.com/reel/10000000003"
    evidence = dict.fromkeys((first, second, other), "On-screen text: Python coding tutorial")
    evidence[second] = "On-screen text: AI image generation and machine learning"
    monkeypatch.setattr(bot.bot_video.video_reader, "read_video", evidence.__getitem__)
    first_reply = deliver(first).await_args
    deliver(other, user=202)
    deliver(second)

    queued = deliver("/topics").await_args.args[0]
    assert first in queued and other not in queued

    next_reply = deliver(
        callback=first_reply.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
    ).await_args
    text = next_reply.args[0]
    assert "Filed under Information Technology / Coding" in text
    assert "Python coding tutorial" in text
    assert "Next video" in text and second in text and other not in text
    assert "AI image generation" in text

    skip = next_reply.kwargs["reply_markup"].inline_keyboard[1][0].callback_data
    assert "Send another video" in deliver(callback=skip).await_args.args[0]
    assert other in deliver("/topics", user=202).await_args.args[0]


def test_unavailable_video_can_be_filed_from_caption_or_skipped(worker):
    response = deliver("Python coding lesson https://fb.watch/demo/")
    assert "Information Technology / Coding" in response.await_args.args[0]
    assert "No video summary available" in response.await_args.args[0]
    skip = response.await_args.kwargs["reply_markup"].inline_keyboard[1][0].callback_data
    assert "filing skipped" in deliver(callback=skip).await_args.args[0]
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        assert service.list_bookmarks(db, uid)[0][0]["category_id"] is None


def test_upload_replaces_fallback_and_requires_fresh_approval(worker, monkeypatch):
    url = "https://www.instagram.com/reel/demo/"
    first = deliver(url).await_args
    old_accept = first.kwargs["reply_markup"].inline_keyboard[0][0].callback_data

    async def download(custom_path):
        custom_path.write_bytes(b"test video")

    def read_local(path):
        assert path.read_bytes() == b"test video"
        return "Speech excerpt: an introduction to Python programming"

    monkeypatch.setattr(bot.bot_video.video_reader, "read_video_file", read_local)
    attachment = SimpleNamespace(
        file_size=10, get_file=AsyncMock(return_value=SimpleNamespace(download_to_drive=download))
    )
    fresh = deliver(url, caption=True, video=attachment).await_args
    assert "Speech excerpt" in fresh.args[0]
    assert "unavailable" in deliver(callback=old_accept).await_args.args[0]
    picker = deliver(
        callback=fresh.kwargs["reply_markup"].inline_keyboard[0][1].callback_data
    ).await_args
    education = next(
        b for row in picker.kwargs["reply_markup"].inline_keyboard for b in row if b.text == "Education"
    )
    confirm = deliver(callback=education.callback_data).await_args
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        item = service.list_bookmarks(db, uid)[0][0]
        assert item["category_id"] is None
    assert (
        "Filed under Education"
        in deliver(
            callback=confirm.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
        ).await_args.args[0]
    )


def test_captures_video_caption_and_uses_friendly_webpage_fallbacks(worker):
    video = "https://youtu.be/oU9MgKC4vCg"
    assert (
        "A guide to animation"
        in deliver(f"A guide to animation\n{video}", caption=True).await_args.args[0]
    )
    homepage = deliver("https://www.youtube.com").await_args.args[0]
    assert "\n\nYouTube\n" in homepage
    login = deliver("https://www.youtube.com/login").await_args.args[0]
    assert "\n\nYouTube Login\n" in login


def test_facebook_reel_uses_the_telegram_caption(worker):
    url = "https://www.facebook.com/reel/123456/"
    deliver(f"#Metadata\nBuilding an app with an AI agent #AI ＃កូដ\n{url}", caption=True)
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        item = service.list_bookmarks(db, uid)[0][0]
        assert item["title"] == "Building an app with an AI agent"


@pytest.mark.parametrize("url", ["https://example.org/article", "https://www.facebook.com/reel/123456/"])
def test_single_link_name_uses_up_to_three_caption_lines(worker, url):
    reply = deliver(f"#topic\nFirst line\n{url}\nSecond line\n\nThird line\nFourth line", caption=True)
    title = "First line\nSecond line\nThird line"
    assert title in reply.await_args_list[0].args[0]
    assert "Fourth line" not in reply.await_args_list[0].args[0]
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        assert service.list_bookmarks(db, uid)[0][0]["title"] == title


def test_facebook_reel_uses_public_caption_and_repairs_filed_placeholder(worker, monkeypatch):
    url = "https://www.facebook.com/reel/123456/"
    caption = "An AI agent tests a checkout flow. Here's the full walkthrough."
    monkeypatch.setattr(bot.bot_video.video_reader, "read_video", lambda _: "On-screen text: AI tools")
    monkeypatch.setattr(
        bot.bot_video,
        "fetch_metadata",
        lambda _: bot.PageMetadata(
            f"1K views · 25 reactions | {caption} #AI #AgentBrowser | Example Author",
            "An AI agent tests a checkout flow...",
        ),
    )
    proposal = deliver(url).await_args
    accept = proposal.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
    assert "Filed under" in deliver(callback=accept).await_args.args[0]
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        item = service.list_bookmarks(db, uid)[0][0]
        assert item["title"] == caption
        service.update_bookmark(db, uid, item["id"], title="Facebook")
    assert "Already saved" in deliver(url).await_args.args[0]
    with worker() as db:
        repaired = service.get_bookmark(db, uid, item["id"])
        assert repaired["title"] == caption
        assert repaired["category_id"] == item["category_id"]
        service.update_bookmark(db, uid, item["id"], title="My notes")
    deliver(url)
    with worker() as db:
        assert service.get_bookmark(db, uid, item["id"])["title"] == "My notes"


def test_long_video_caption_saves_a_short_title(worker):
    url = "https://www.facebook.com/reel/123456/"
    caption = "A C# tutorial for beginners. " + "This is more detail from the video caption. " * 5
    deliver(f"{caption} #Coding\n{url}", caption=True)
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        title = service.list_bookmarks(db, uid)[0][0]["title"]
    assert title.startswith("A C# tutorial for beginners.")
    assert len(title) <= 120 and title.endswith("…")
    assert "#Coding" not in title


def test_resaving_a_placeholder_video_title_uses_new_metadata(worker, monkeypatch):
    url = "https://youtu.be/oU9MgKC4vCg"
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        item, _ = service.create_bookmark(db, uid, url, title="youtu.be")
    monkeypatch.setattr(bot, "fetch_metadata", lambda url: bot.PageMetadata("Animation Fundamentals"))
    assert "Animation Fundamentals" in deliver(url).await_args.args[0]
    with worker() as db:
        service.update_bookmark(db, uid, item["id"], title="My animation notes")
    assert "My animation notes" in deliver(url).await_args.args[0]


def test_capture_can_file_into_users_existing_custom_category(worker, monkeypatch):
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        service.create_category(db, uid, "Home Gardening")
    monkeypatch.setattr(
        bot,
        "fetch_metadata",
        lambda url: bot.PageMetadata("Home gardening guide", "Tips for home gardening"),
    )
    assert "Saved under Home Gardening" in deliver("https://example.org/item/42").await_args.args[0]
    assert "leave it unsorted" in deliver("https://example.org/item/42", user=202).await_args.args[0]


def test_five_distinct_tiktok_videos_create_private_source_category(worker):
    profile = "https://www.tiktok.com/@marcelodesignx"
    deliver(profile + "?is_from_webapp=1&sender_device=pc")
    deliver(profile + "?sender_device=mobile")
    for i in range(1, 5):
        deliver(f"https://m.tiktok.com/@creator/video/{i}")
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        assert all(category["name"] != "TikTok" for category in service.list_categories(db, uid))
        manual, _ = service.create_bookmark(db, uid, "https://tiktok.com/@another", category_id=None)

    fifth = deliver("https://tiktok.com/@creator/video/5").await_args.args[0]
    assert "Suggested folder:" in fifth
    assert "leave it unsorted" in deliver(profile, user=202).await_args.args[0]
    with worker() as db:
        folder = next(
            category for category in service.list_categories(db, uid) if category["name"] == "TikTok"
        )
        assert folder["user_id"] == uid
        assert service.list_bookmarks(db, uid, category_id=folder["id"])[1] == 5
        assert service.get_bookmark(db, uid, manual["id"])["category_id"] is None
        service.update_category(db, uid, folder["id"], name="TikTok videos")

    deliver("https://tiktok.com/@creator/video/6")
    with worker() as db:
        assert service.list_bookmarks(db, uid, category_id=folder["id"])[1] == 6


def test_private_auth_and_rate_limit(worker, monkeypatch):
    assert deliver("/web", chat="group").await_count == 0
    monkeypatch.setenv("DASHBOARD_URL", "https://dashboard.example/")
    login = deliver("/web")
    link = login.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
    assert link.text == "🔗 Open dashboard"
    assert link.web_app.url == "https://dashboard.example/telegram"
    assert "#token" not in login.await_args.args[0]
    assert login.await_args.kwargs["protect_content"]
    assert login.await_args.kwargs["disable_web_page_preview"]
    context = SimpleNamespace(bot_data={"limiter": bot.RateLimiter(maximum=1)})
    deliver("/help", context=context)
    assert "wait a minute" in deliver("/web", context=context).await_args.args[0]


def test_dashboard_callback_uses_clickable_loopback_address(worker, monkeypatch):
    monkeypatch.setenv("DASHBOARD_URL", "http://localhost:8000")
    monkeypatch.delenv("VERCEL_PROJECT_PRODUCTION_URL", raising=False)
    reply = deliver(callback="web").await_args
    link = reply.kwargs["reply_markup"].inline_keyboard[0][0]
    assert link.url == "http://127.0.0.1:8000/#return_to_localhost=1"
    assert reply.kwargs["protect_content"]
    assert "this computer" in reply.args[0]


@pytest.mark.parametrize(
    ("configured", "expected", "in_telegram"),
    [
        ("https://dashboard.example/", "https://dashboard.example/telegram", True),
        ("http://localhost:8000", "http://127.0.0.1:8000/#return_to_localhost=1", False),
    ],
)
def test_dashboard_buttons_open_the_site_directly(worker, monkeypatch, configured, expected, in_telegram):
    monkeypatch.setenv("DASHBOARD_URL", configured)
    monkeypatch.delenv("VERCEL_PROJECT_PRODUCTION_URL", raising=False)
    for message in ("/start", "https://github.com/example/work", "/bookmarks", "/categories", "/search github"):
        reply = deliver(message).await_args
        dashboard = next(
            button
            for row in reply.kwargs["reply_markup"].inline_keyboard
            for button in row
            if button.text.endswith("Open dashboard")
        )
        if in_telegram:
            assert dashboard.web_app.url == expected
            assert dashboard.url is None
        else:
            assert dashboard.url == expected
        assert dashboard.callback_data is None


@pytest.mark.parametrize(
    ("configured", "production_host", "expected"),
    [
        (' DASHBOARD_URL="https://dashboard.example"\n', "", "https://dashboard.example/login"),
        ("", "dashboard.vercel.app", "https://dashboard.vercel.app/login"),
        ("invalid address", "dashboard.vercel.app", "https://dashboard.vercel.app/login"),
        ("http://localhost:8000", "dashboard.vercel.app", "https://dashboard.vercel.app/login"),
        ("https://custom.example", "dashboard.vercel.app", "https://custom.example/login"),
    ],
)
def test_dashboard_login_resolves_deployment_address(
    worker, monkeypatch, configured, production_host, expected
):
    monkeypatch.setenv("DASHBOARD_URL", configured)
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", production_host)
    reply = deliver("/login").await_args
    assert reply.kwargs["reply_markup"].inline_keyboard[0][0].url == expected


def test_start_offers_sign_in_and_login_deep_link_returns_private_button(worker, monkeypatch):
    monkeypatch.setenv("DASHBOARD_URL", "https://dashboard.example/")
    welcome = deliver("/start", user=303).await_args
    rows = welcome.kwargs["reply_markup"].inline_keyboard
    sign_in = next(button for row in rows for button in row if button.text == "🔐 Sign in to dashboard")
    for reply in (
        deliver(callback=sign_in.callback_data, user=303),
        deliver("/login", user=303),
        deliver("/start login", user=303),
    ):
        call = reply.await_args
        assert call.kwargs["protect_content"]
        link = call.kwargs["reply_markup"].inline_keyboard[0][0].url
        assert link.startswith("https://dashboard.example/login#token=")


def test_new_bot_user_stays_signed_out_until_dashboard_login(worker):
    welcome = deliver("/start", user=303).await_args
    rows = welcome.kwargs["reply_markup"].inline_keyboard
    assert [button.callback_data for row in rows for button in row] == [
        "login",
        "lang:en",
        "lang:km",
        "lang:zh",
    ]
    reply = deliver("/login", user=303).await_args
    link = reply.kwargs["reply_markup"].inline_keyboard[0][0].url
    assert "signed out" in deliver("/bookmarks", user=303).await_args.args[0].lower()
    with worker() as db:
        token = parse_qs(urlsplit(link).fragment)["token"][0]
        assert auth.set_up_password(db, token, "reader303", PASSWORD)
    assert "My Bookmarks" in {
        button.text
        for row in deliver("/start", user=303).await_args.kwargs["reply_markup"].inline_keyboard
        for button in row
    }
    saved = deliver("https://youtu.be/example", user=303).await_args.args[0]
    assert "Link saved" in saved and "leave it unsorted" in saved


@pytest.mark.parametrize("command", ["/create_account", "/start create_account"])
def test_create_account_returns_a_private_setup_link(worker, monkeypatch, command):
    monkeypatch.setenv("DASHBOARD_URL", "https://dashboard.example/")
    response = deliver(command, user=303).await_args
    assert response.kwargs["protect_content"]
    link = response.kwargs["reply_markup"].inline_keyboard[0][0].url
    assert link.startswith("https://dashboard.example/login#")
    params = parse_qs(urlsplit(link).fragment)
    assert params["setup"] == ["1"]
    with worker() as db:
        assert auth.set_up_password(db, params["token"][0], "reader303", PASSWORD)

    response = deliver(command, user=303).await_args
    assert "already have an account" in response.args[0]
    assert response.kwargs["reply_markup"].inline_keyboard[0][0].url == "https://dashboard.example/login"


def test_dashboard_sign_in_updates_the_telegram_login_prompt(worker):
    deliver("/logout")
    deliver("/login")
    telegram = SimpleNamespace(edit_message_text=AsyncMock())
    asyncio.run(bot.refresh_login_prompts(telegram))
    telegram.edit_message_text.assert_not_awaited()

    with worker() as db:
        assert auth.login_with_password(db, "reader101", PASSWORD)

    asyncio.run(bot.refresh_login_prompts(telegram))
    call = telegram.edit_message_text.await_args.kwargs
    assert call["chat_id"] == 101 and call["message_id"] == 55
    assert "Signed in" in call["text"]
    assert any(
        button.text == "My Bookmarks" for row in call["reply_markup"].inline_keyboard for button in row
    )
    asyncio.run(bot.refresh_login_prompts(telegram))
    telegram.edit_message_text.assert_awaited_once()

    with worker() as db:
        user = service.get_or_create_user(db, 101)
        auth.sign_out_account(db, user.id)
    asyncio.run(bot.refresh_login_prompts(telegram))
    sign_out = telegram.edit_message_text.await_args.kwargs
    assert sign_out["message_id"] == 55
    assert "Signed out" in sign_out["text"]
    assert sign_out["reply_markup"].inline_keyboard[0][0].callback_data == "login"


def test_logout_locks_bookmark_actions_until_explicit_login(worker):
    saved = deliver("https://youtube.com/watch?v=saved")
    change = saved.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
    assert "Signed out" in deliver("/logout").await_args.args[0]

    for reply in (
        deliver("/start"),
        deliver("/bookmarks"),
        deliver("/search youtube"),
        deliver("/stats"),
        deliver("/categories"),
        deliver("/web"),
        deliver("https://youtube.com/watch?v=while-signed-out"),
        deliver(callback=change),
    ):
        assert "signed out" in reply.await_args.args[0].lower()
        rows = reply.await_args.kwargs["reply_markup"].inline_keyboard
        callbacks = [button.callback_data for row in rows for button in row]
        assert callbacks[0] == "login"
        assert all(c == "login" or c.startswith("lang:") for c in callbacks)

    assert deliver(callback="login").await_args.kwargs["reply_markup"]
    assert "signed out" in deliver("/bookmarks").await_args.args[0].lower()
    with worker() as db:
        assert auth.login_with_password(db, "reader101", PASSWORD)
    recent = deliver("/bookmarks").await_args.args[0]
    assert "watch?v=saved" in recent
    assert "while-signed-out" not in recent


def test_invalid_token_does_not_escape_worker(monkeypatch, caplog, capsys):
    import logging
    import traceback

    from telegram.error import InvalidToken
    from telegram.ext import ExtBot

    credential = "12345:dummy-for-offline-regression"
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", credential)

    async def reject(self, *args, **kwargs):
        logging.getLogger("httpx").warning("Request to /bot%s/getMe failed", credential)
        raise InvalidToken(f"Rejected token {credential}")

    monkeypatch.setattr(ExtBot, "get_me", reject)
    with pytest.raises(SystemExit) as stopped:
        bot.main()
    captured = capsys.readouterr()
    output = (
        caplog.text + captured.out + captured.err + "".join(traceback.format_exception(stopped.value))
    )
    assert credential not in output
    assert "TELEGRAM_BOT_TOKEN" in str(stopped.value)


def test_interrupt_during_polling_shutdown(monkeypatch, capsys):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "12345:offline-test")

    def interrupt(self, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(bot.Application, "run_polling", interrupt)
    try:
        bot.main()
    except KeyboardInterrupt:
        pytest.fail("Polling shutdown exposed a KeyboardInterrupt")
    assert "Bot stopped." in capsys.readouterr().out


@pytest.mark.parametrize("url", ["http://localhost:5173", "https://dashboard.example/"])
def test_configures_native_chat_menu(monkeypatch, url):
    monkeypatch.setenv("TELEGRAM_MINI_APP_URL", url)
    telegram = SimpleNamespace(set_my_commands=AsyncMock(), set_chat_menu_button=AsyncMock())
    asyncio.run(bot.configure_chat_menu(telegram))
    commands = telegram.set_my_commands.await_args.args[0]
    assert "web" in {command.command for command in commands}
    menu = telegram.set_chat_menu_button.await_args.kwargs["menu_button"]
    if url.startswith("https:"):
        assert isinstance(menu, MenuButtonWebApp)
        assert menu.text == "Open" and menu.web_app.url == "https://dashboard.example/telegram"
    else:
        assert isinstance(menu, MenuButtonCommands)


def test_start_and_language_command_switch_between_en_km_zh(worker):
    start_reply = deliver("/start").await_args
    start_callbacks = [b.callback_data for row in start_reply.kwargs["reply_markup"].inline_keyboard for b in row]
    assert {"lang:en", "lang:km", "lang:zh"}.issubset(start_callbacks)

    lang_reply = deliver("/language").await_args
    lang_buttons = [b.callback_data for row in lang_reply.kwargs["reply_markup"].inline_keyboard for b in row]
    assert lang_buttons == ["lang:en", "lang:km", "lang:zh"]

    km_reply = deliver(callback="lang:km").await_args
    assert "ភាសាខ្មែរ" in km_reply.args[0]
    assert "តំណភ្ជាប់" in deliver("/help").await_args.args[0]

    zh_reply = deliver(callback="lang:zh").await_args
    assert "中文" in zh_reply.args[0]
    assert "欢迎使用 Smart Bookmark" in deliver("/start").await_args.args[0]

    en_reply = deliver(callback="lang:en").await_args
    assert "Language set to English." in en_reply.args[0]


def test_bot_add_create_and_filter_tags(worker):
    saved = deliver("https://docs.python.org/3/tutorial/").await_args
    buttons = [b for row in saved.kwargs["reply_markup"].inline_keyboard for b in row]
    assert not any(b.text == "➕ Create tag" for b in buttons)
    add_tag_cb = next(b.callback_data for b in buttons if b.text == "🏷 Add tag")
    assert add_tag_cb.startswith("tagpick:")

    picker = deliver(callback=add_tag_cb).await_args
    picker_buttons = [b for row in picker.kwargs["reply_markup"].inline_keyboard for b in row]
    create_tag_cb = next(b.callback_data for b in picker_buttons if b.text == "➕ Create tag")

    prompt = deliver(callback=create_tag_cb).await_args
    assert "tag name" in prompt.args[0].lower()
    item_id = create_tag_cb.split(":")[1]
    updated = deliver(
        "Python, Beginner",
        reply_to=SimpleNamespace(text=prompt.args[0], from_user=SimpleNamespace(id=405)),
    ).await_args
    assert "#Python" in updated.args[0] and "#Beginner" in updated.args[0]

    tags_reply = deliver("/tags").await_args
    tag_buttons = [b for row in tags_reply.kwargs["reply_markup"].inline_keyboard for b in row]
    python_btn = next(b for b in tag_buttons if b.text == "#Python")
    filtered = deliver(callback=python_btn.callback_data).await_args
    assert "Tag #Python (1)" in filtered.args[0]
    assert "docs.python.org" in filtered.args[0]

    # Standalone /newtag works too and toggling multiple tags keeps previous ones
    created = deliver("/newtag Backend").await_args
    assert "Created tag #Backend" in created.args[0]
    picker = deliver(callback=f"tagpick:{item_id}:0").await_args
    backend_cb = next(
        b.callback_data for row in picker.kwargs["reply_markup"].inline_keyboard for b in row if b.text == "#Backend"
    )
    toggled = deliver(callback=backend_cb).await_args
    assert "#Python" in toggled.args[0] and "#Beginner" in toggled.args[0] and "#Backend" in toggled.args[0]


def test_tag_shortcuts_preserve_folder_buttons_and_manual_history(worker, monkeypatch):
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        other = service.get_or_create_user(db, 202).id
        service.create_bookmark(db, uid, "https://example.org/old", tags=["Python", "Study"])
        service.create_bookmark(db, other, "https://example.org/private", tags=["Private"])
        service.create_tag(db, uid, "Backend")
    title = "Python coding tutorial for backend beginners"
    monkeypatch.setattr(bot, "fetch_metadata", lambda _: bot.PageMetadata(title))
    saved = deliver("https://example.org/lesson").await_args

    def shortcuts(reply):
        return [
            b for row in reply.kwargs["reply_markup"].inline_keyboard for b in row
            if (b.callback_data or "").startswith(("tagon:", "tagoff:"))
        ]

    choices = shortcuts(saved)
    assert len(choices) == 5
    assert choices[-1].text == "🕘 Last used: #Study"
    assert all("Private" not in b.text for b in choices)
    action = choices[-1].callback_data
    assert "unavailable" in deliver(user=202, callback=action).await_args.args[0]
    added = deliver(saved.args[0], callback=action, reply_markup=saved.kwargs["reply_markup"]).await_args
    assert "#Study" in added.args[0] and "#Python" in added.args[0]
    assert any(
        b.text == "Choose folder" for row in added.kwargs["reply_markup"].inline_keyboard for b in row
    )
    remove = shortcuts(added)[-1]
    assert remove.text == "✅ 🕘 Last used: #Study"
    removed = deliver(added.args[0], callback=remove.callback_data, reply_markup=added.kwargs["reply_markup"])
    assert "#Study" not in removed.await_args.args[0]
    assert "#Python" in removed.await_args.args[0]


def test_youtube_7step_analysis_summary_tags_and_folder_approval(worker, monkeypatch):
    from app.youtube_reader import YouTubeAnalysis

    url = "https://www.youtube.com/watch?v=80lTOskNLq8"
    original_title = "【Nano Banana 教程】全網最全！所有提示詞都打包給你！"
    monkeypatch.setattr(bot, "fetch_metadata", lambda _: bot.PageMetadata(original_title))
    monkeypatch.setattr(
        bot.youtube_reader,
        "analyze_youtube",
        lambda u, p, c: YouTubeAnalysis(
            signals=bot.PageMetadata(
                f"{original_title} [Nano Banana Tutorial] All AI prompts packaged for you",
                "AI image generation prompts and tutorial",
                "Complete prompt guide for Nano Banana AI",
            ),
            caption=c,
            language="zh-TW",
            summary="Nano Banana Tutorial: Complete guide to AI prompts and visualization effects.",
        ),
    )

    reply = deliver(url).await_args
    text = reply.args[0]
    assert "Language: zh-TW" in text
    assert "Summary: Nano Banana Tutorial" in text
    assert "#AI" in text and "#Tutorial" in text
    assert "Suggested folder: Artificial Intelligence" in text
    accept_btn = reply.kwargs["reply_markup"].inline_keyboard[0][0]
    assert accept_btn.text == "✅ Accept Artificial Intelligence"

    # Before approval, category_id stays None while English summary and tags are saved
    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        item = service.list_bookmarks(db, uid)[0][0]
        assert item["title"] == original_title
        assert item["category_id"] is None
        assert "Nano Banana Tutorial" in (item["description"] or "")
        assert {"AI", "Tutorial"}.issubset({t["name"] for t in item["tags"]})

    # Tapping Accept approves and files under Artificial Intelligence
    approved = deliver(callback=accept_btn.callback_data).await_args
    assert "Saved under Artificial Intelligence" in approved.args[0]


def test_video_shows_four_related_folders_and_last_choice(worker, monkeypatch):
    from app.youtube_reader import YouTubeAnalysis

    with worker() as db:
        uid = service.get_or_create_user(db, 101).id
        other = service.get_or_create_user(db, 202).id
        related = ["Python coding", "Python projects", "Python tools", "Python lessons"]
        for name in related:
            service.create_category(db, uid, name)
        recent = service.create_category(db, uid, "Reading later")
        service.create_bookmark(db, uid, "https://example.org/read", category_id=recent["id"])
        private = service.create_category(db, other, "Private Python")
        service.create_bookmark(db, other, "https://example.org/private", category_id=private["id"])

    title = "Python coding projects, tools and lessons"
    monkeypatch.setattr(bot, "fetch_metadata", lambda _: bot.PageMetadata(title))
    monkeypatch.setattr(
        bot.youtube_reader, "analyze_youtube",
        lambda u, p, c: YouTubeAnalysis(signals=p, caption=c, language="en", summary=title),
    )
    reply = deliver("https://youtu.be/kqtD5dpn9C8").await_args
    rows = reply.kwargs["reply_markup"].inline_keyboard
    choices = [row[0] for row in rows if row[0].callback_data.startswith("set:")]
    assert len(choices) == 5
    assert len({b.callback_data for b in choices}) == 5
    assert all("Python" in b.text or "Programming" in b.text for b in choices[:4])
    assert choices[-1].text == "🕘 Last used: Reading later"
    assert all("Private" not in b.text for b in choices)
    assert "unavailable" in deliver(user=202, callback=choices[-1].callback_data).await_args.args[0]
    assert "Saved under Reading later" in deliver(callback=choices[-1].callback_data).await_args.args[0]
    monkeypatch.setattr(bot.bot_video.video_reader, "read_video", lambda _: title)
    social = deliver("https://www.instagram.com/reel/pythonlessons/").await_args
    shortcuts = [
        b for row in social.kwargs["reply_markup"].inline_keyboard for b in row
        if b.callback_data.startswith("vr:accept:")
    ]
    assert len(shortcuts) == 5
    assert shortcuts[-1].text == "🕘 Last used: Reading later"
    selected = shortcuts[1]
    assert f"Filed under {selected.text}" in deliver(callback=selected.callback_data).await_args.args[0]
    with worker() as db:
        assert bot.bot_folders.last_folder(db, uid).name == selected.text


def test_last_choice_is_unique_and_does_not_displace_a_related_option():
    folders = [{"id": i, "name": f"Topic {i}"} for i in range(5)]
    rows = bot.bot_folders.choice_rows(folders, SimpleNamespace(**folders[1]), str)
    assert [row[0].callback_data for row in rows] == ["0", "2", "3", "4", "1"]
    assert len(bot.bot_folders.choice_rows(folders, None, str)) == 4
    assert bot.bot_folders.choice_rows([], None, str) == []
