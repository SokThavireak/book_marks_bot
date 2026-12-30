import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/bookmark_media_card.dart';
import '../widgets/ui_kit.dart';
import 'bookmark_detail_screen.dart';

class _ChatExchange {
  const _ChatExchange({
    required this.question,
    required this.answer,
  });

  final String question;
  final AskLibraryAnswer answer;
}

class AskLibraryScreen extends StatefulWidget {
  const AskLibraryScreen({super.key, required this.store});

  final LibraryStore store;

  @override
  State<AskLibraryScreen> createState() => _AskLibraryScreenState();
}

class _AskLibraryScreenState extends State<AskLibraryScreen> {
  final TextEditingController _questionController = TextEditingController();
  final List<_ChatExchange> _history = [];

  static const List<String> _samplePrompts = [
    'Which Flutter tutorials did I save?',
    'What quick pasta or ramen recipes do I have?',
    'Show my Tokyo travel links',
  ];

  @override
  void dispose() {
    _questionController.dispose();
    super.dispose();
  }

  void _ask([String? overrideQuery]) {
    final String query = (overrideQuery ?? _questionController.text).trim();
    if (query.isEmpty) return;
    final AskLibraryAnswer answer = widget.store.askLibrary(query);
    setState(() {
      _history.add(_ChatExchange(question: query, answer: answer));
      _questionController.clear();
    });
    FocusScope.of(context).unfocus();
  }

  @override
  Widget build(BuildContext context) {
    return ChildScreenScaffold(
      title: 'Ask my library',
      subtitle: 'Library search · grounded in your saved bookmarks',
      body: Column(
        children: [
          Expanded(
            child: _history.isEmpty
                ? SingleChildScrollView(
                    padding: const EdgeInsets.fromLTRB(20, 8, 20, 20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Container(
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            color: kWarmSurface,
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: const Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'Mode: Library search',
                                style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w700,
                                  color: kNearBlack,
                                ),
                              ),
                              SizedBox(height: 4),
                              Text(
                                'Searches titles, tags, notes, domains, and folder paths locally on your device. Every answer links directly to your saved bookmarks.',
                                style: TextStyle(
                                  fontSize: 13,
                                  color: kMutedInk,
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 18),
                        const Text(
                          'Try asking',
                          style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w700,
                            color: kNearBlack,
                          ),
                        ),
                        const SizedBox(height: 8),
                        for (final String prompt in _samplePrompts)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: AppActionButton(
                              label: prompt,
                              compact: true,
                              onPressed: () => _ask(prompt),
                            ),
                          ),
                      ],
                    ),
                  )
                : ListView.builder(
                    padding: const EdgeInsets.fromLTRB(20, 4, 20, 16),
                    itemCount: _history.length,
                    itemBuilder: (context, index) {
                      final _ChatExchange item = _history[index];
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 18),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Align(
                              alignment: Alignment.centerRight,
                              child: Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 14,
                                  vertical: 10,
                                ),
                                decoration: BoxDecoration(
                                  color: kNearBlack,
                                  borderRadius: BorderRadius.circular(14),
                                ),
                                child: Text(
                                  item.question,
                                  style: const TextStyle(
                                    fontSize: 14,
                                    color: kWarmBackground,
                                  ),
                                ),
                              ),
                            ),
                            const SizedBox(height: 10),
                            Container(
                              padding: const EdgeInsets.all(14),
                              decoration: BoxDecoration(
                                color: kWarmSurface,
                                borderRadius: BorderRadius.circular(14),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    item.answer.modeLabel,
                                    style: const TextStyle(
                                      fontSize: 12,
                                      fontWeight: FontWeight.w700,
                                      color: kMutedInk,
                                    ),
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    item.answer.summary,
                                    style: const TextStyle(
                                      fontSize: 14,
                                      color: kNearBlack,
                                    ),
                                  ),
                                  if (item.answer.matches.isEmpty) ...[
                                    const SizedBox(height: 10),
                                    AppActionButton(
                                      label: 'Refine query',
                                      compact: true,
                                      onPressed: () {
                                        _questionController.text =
                                            item.question;
                                      },
                                    ),
                                  ] else ...[
                                    const SizedBox(height: 10),
                                    GridView.builder(
                                      shrinkWrap: true,
                                      physics:
                                          const NeverScrollableScrollPhysics(),
                                      itemCount: item.answer.matches.length,
                                      gridDelegate:
                                          const SliverGridDelegateWithFixedCrossAxisCount(
                                        crossAxisCount: 2,
                                        crossAxisSpacing: 10,
                                        mainAxisSpacing: 10,
                                        childAspectRatio: 1.0,
                                      ),
                                      itemBuilder: (context, mIdx) {
                                        final BookmarkItem bm =
                                            item.answer.matches[mIdx];
                                        final Color folderColor = widget.store
                                                .folderById(bm.folderId)
                                                ?.color ??
                                            const Color(0xFF95EAF0);
                                        return BookmarkMediaCard(
                                          store: widget.store,
                                          bookmark: bm,
                                          accentColor: folderColor,
                                          onTap: () {
                                            widget.store
                                                .recordBookmarkOpened(bm.id);
                                            Navigator.of(context).push(
                                              MaterialPageRoute<void>(
                                                builder: (_) =>
                                                    BookmarkDetailScreen(
                                                  store: widget.store,
                                                  bookmarkId: bm.id,
                                                ),
                                              ),
                                            );
                                          },
                                        );
                                      },
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 14),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _questionController,
                    textInputAction: TextInputAction.send,
                    onSubmitted: (_) => _ask(),
                    decoration: appInputDecoration(
                      hint: 'Ask about your saved links',
                      radius: 22,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                AppActionButton(
                  label: 'Ask',
                  primary: true,
                  compact: true,
                  onPressed: _ask,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
