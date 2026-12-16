"""Phase 10 tests for Smart Custom Folders covering all 10 required scenarios."""

import pytest
from app import service, smart_folders
from app.db import Base
from app.page_metadata import PageMetadata
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture
def sessions(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'smart.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        service.seed_categories(db)
        u1 = service.get_or_create_user(db, 1001, "alice", "Alice").id
        u2 = service.get_or_create_user(db, 2002, "bob", "Bob").id
    yield factory, u1, u2
    engine.dispose()


def test_scenario_1_my_ai_tools_and_nano_banana(sessions):
    factory, uid, _ = sessions
    with factory() as db:
        folder = service.create_category(
            db,
            uid,
            "My AI Tools",
            description="Artificial intelligence applications, image generation, ChatGPT, Claude, Gemini and automation tools.",
        )
        assert "artificial intelligence" in (folder["auto_keywords"] or "").lower()
        assert "image generation" in (folder["auto_keywords"] or "").lower()

        cats = service.list_categories(db, uid)
        recs = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://www.youtube.com/watch?v=80lTOskNLq8",
            "",
            PageMetadata(
                "Nano Banana AI Tutorial - Complete Image Generation Prompts Guide",
                "AI image generation prompts for ChatGPT and Nano Banana",
            ),
        )
        assert recs and recs[0].category["name"] == "My AI Tools"
        assert recs[0].reason


def test_scenario_2_my_coding_and_python_tutorial(sessions):
    factory, uid, _ = sessions
    with factory() as db:
        service.create_category(db, uid, "My Coding")
        cats = service.list_categories(db, uid)
        recs = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://www.youtube.com/watch?v=kqtD5dpn9C8",
            "",
            PageMetadata("Python for Beginners - Learn Coding with Python in 1 Hour"),
        )
        assert recs and recs[0].category["name"] == "My Coding"


def test_scenario_3_fitness_and_workout_video(sessions):
    factory, uid, _ = sessions
    with factory() as db:
        service.create_category(db, uid, "Fitness")
        cats = service.list_categories(db, uid)
        recs = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://www.youtube.com/watch?v=workout1234",
            "",
            PageMetadata("20 Minute Full Body HIIT Workout at Home", "No equipment gym cardio exercise"),
        )
        assert recs and recs[0].category["name"] == "Fitness"


def test_scenario_4_generic_folder_uses_description_and_history(sessions):
    factory, uid, _ = sessions
    with factory() as db:
        generic = service.create_category(db, uid, "My Learning")
        cats = service.list_categories(db, uid)
        # Without description or history, generic "My Learning" should NOT match Python AI tutorial
        recs_before = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://example.org/python-ai",
            "",
            PageMetadata("Python AI Agents Workshop"),
        )
        assert not any(r.category["id"] == generic["id"] for r in recs_before)

        # Adding description + approved bookmark history enables matching
        service.update_category(
            db,
            uid,
            generic["id"],
            description="AI programming tutorials, Python agents and machine learning study notes",
        )
        service.create_bookmark(
            db,
            uid,
            "https://example.org/prev-ai-py",
            title="Building AI Agents in Python Tutorial",
            category_id=generic["id"],
        )
        cats = service.list_categories(db, uid)
        recs_after = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://example.org/new-ai-py",
            "",
            PageMetadata("Python AI Agents Deep Dive Tutorial"),
        )
        assert recs_after and recs_after[0].category["name"] == "My Learning"


def test_scenario_5_learning_from_rejections_and_manual_moves(sessions):
    factory, uid, _ = sessions
    with factory() as db:
        custom = service.create_category(db, uid, "My Learning")
        cats = service.list_categories(db, uid)
        ai_default = next(c for c in cats if c["name"] == "Artificial Intelligence")

        # User repeatedly moves AI programming tutorials from Artificial Intelligence into My Learning
        for i in range(3):
            item, _ = service.create_bookmark(
                db,
                uid,
                f"https://example.org/ai-agent-{i}",
                title=f"AI Coding Agents Tutorial Part {i}",
                category_id=ai_default["id"],
                automatic_category=True,
            )
            service.record_folder_feedback(
                db,
                uid,
                action="rejected",
                bookmark_id=item["id"],
                suggested_category_id=ai_default["id"],
            )
            service.update_bookmark(db, uid, item["id"], category_id=custom["id"])

        recs = smart_folders.recommend_folders(
            db,
            uid,
            service.list_categories(db, uid),
            "https://example.org/ai-agent-next",
            "",
            PageMetadata("AI Coding Agents Tutorial Part 4"),
        )
        assert recs and recs[0].category["name"] == "My Learning"
        assert "learned" in recs[0].reason.lower() or "previously saved" in recs[0].reason.lower()

        # Resetting recommendation history clears learned preferences
        service.reset_recommendation_history(db, uid)


def test_scenario_6_five_similar_bookmarks_suggest_new_folder(sessions):
    factory, uid, _ = sessions
    with factory() as db:
        urls = [
            ("https://www.facebook.com/reel/1001", "Nano Banana AI Image Generation Guide"),
            ("https://www.tiktok.com/@creator/video/10000000001", "Best Midjourney Prompts for AI Image"),
            ("https://www.youtube.com/watch?v=img00000001", "Flux Stable Diffusion AI Art Workflow"),
            ("https://www.instagram.com/reel/img1004/", "Ideogram AI Image Generation Prompts"),
            ("https://example.org/blog/ai-prompts", "Complete Prompt Pack for Image Generation"),
        ]
        for url, title in urls:
            service.create_bookmark(db, uid, url, title=title, category_id=None)

        suggestions = service.list_folder_suggestions(db, uid)
        assert any(s["topic_key"] == "ai-image-generation" and s["count"] == 5 for s in suggestions)

        # Dismissing prevents repeated suggestion
        service.dismiss_folder_suggestion(db, uid, "ai-image-generation")
        assert not any(s["topic_key"] == "ai-image-generation" for s in service.list_folder_suggestions(db, uid))


def test_scenario_7_deleted_folder_never_recommended(sessions):
    factory, uid, _ = sessions
    with factory() as db:
        folder = service.create_category(db, uid, "Fitness", description="Workouts, gym and cardio")
        service.delete_category(db, uid, folder["id"])
        cats = service.list_categories(db, uid)
        recs = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://example.org/workout",
            "",
            PageMetadata("Morning Cardio Gym Workout"),
        )
        assert not any(r.category["id"] == folder["id"] for r in recs)


def test_scenario_8_two_users_same_folder_name_isolated(sessions):
    factory, u1, u2 = sessions
    with factory() as db:
        f1 = service.create_category(db, u1, "My Workspace", description="Python coding and backend APIs")
        f2 = service.create_category(db, u2, "My Workspace", description="Fitness gym workouts and cardio")

        recs_u1 = smart_folders.recommend_folders(
            db, u1, service.list_categories(db, u1), "https://example.org/py", "", PageMetadata("Python API Guide")
        )
        recs_u2 = smart_folders.recommend_folders(
            db, u2, service.list_categories(db, u2), "https://example.org/py", "", PageMetadata("Python API Guide")
        )
        assert recs_u1 and recs_u1[0].category["id"] == f1["id"]
        assert not any(r.category["id"] == f2["id"] for r in recs_u2)


def test_scenario_9_unrelated_video_not_forced_into_custom_folder(sessions):
    factory, uid, _ = sessions
    with factory() as db:
        ai_folder = service.create_category(db, uid, "My AI Tools", description="ChatGPT Claude prompts")
        fit_folder = service.create_category(db, uid, "Fitness", description="Gym cardio workouts")
        cats = service.list_categories(db, uid)
        recs = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://example.org/vintage-guitar",
            "",
            PageMetadata("Restoring a 1965 Acoustic Guitar Bridge"),
        )
        rec_ids = {r.category["id"] for r in recs}
        assert ai_folder["id"] not in rec_ids
        assert fit_folder["id"] not in rec_ids


def test_scenario_10_multilingual_matching(sessions):
    factory, uid, _ = sessions
    with factory() as db:
        service.create_category(
            db, uid, "My AI Tools", description="AI image generation, prompts, ChatGPT and Claude"
        )
        service.create_category(db, uid, "ទីផ្សារ", description="Digital marketing, branding and ads")
        service.create_category(db, uid, "Cooking", description="Recipes, kitchen and food")
        cats = service.list_categories(db, uid)

        # Chinese AI video -> English folder "My AI Tools"
        zh_ai = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://www.youtube.com/watch?v=80lTOskNLq8",
            "",
            PageMetadata("【Nano Banana 教程】所有提示詞都打包給你！AI image generation prompts"),
        )
        assert zh_ai and zh_ai[0].category["name"] == "My AI Tools"

        # Khmer coding tutorial -> English folder "Programming"
        km_code = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://example.org/km-code",
            "",
            PageMetadata("រៀនសរសេរកូដកម្មវិធីសម្រាប់អ្នកចាប់ផ្តើម"),
        )
        assert km_code and km_code[0].category["name"] == "Programming"

        # English marketing video -> Khmer folder "ទីផ្សារ"
        en_mkt = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://example.org/mkt",
            "",
            PageMetadata("Digital Marketing and Social Media Ads Strategy"),
        )
        assert en_mkt and en_mkt[0].category["name"] == "ទីផ្សារ"

        # Thai cooking video -> English folder "Cooking"
        th_cook = smart_folders.recommend_folders(
            db,
            uid,
            cats,
            "https://example.org/thai-food",
            "",
            PageMetadata("สูตรอาหารไทย ทำอาหารง่ายๆ ที่บ้าน"),
        )
        assert th_cook and th_cook[0].category["name"] == "Cooking"
