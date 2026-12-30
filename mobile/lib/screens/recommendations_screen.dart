import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/bookmark_media_card.dart';
import '../widgets/ui_kit.dart';
import 'bookmark_detail_screen.dart';

class RecommendationsScreen extends StatefulWidget {
  const RecommendationsScreen({super.key, required this.store});

  final LibraryStore store;

  @override
  State<RecommendationsScreen> createState() => _RecommendationsScreenState();
}

class _RecommendationsScreenState extends State<RecommendationsScreen> {
  int _refreshCount = 0;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.store,
      builder: (context, _) {
        final List<RecommendationEntry> items =
            widget.store.recommendations(limit: 20);
        final bool personalized =
            widget.store.preferences.personalizationEnabled;

        return ChildScreenScaffold(
          title: 'Recommendations',
          subtitle: personalized
              ? 'Ranked from pinned topics, recent opens, and your feedback'
              : 'Personalization is off in Settings · showing recent saves',
          trailing: InkWell(
            onTap: () {
              setState(() => _refreshCount += 1);
              showAppSnackBar(context, 'Recommendations refreshed.');
            },
            child: const Padding(
              padding: EdgeInsets.symmetric(vertical: 6, horizontal: 4),
              child: Text(
                'Refresh',
                style: TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w600,
                  color: kNearBlack,
                ),
              ),
            ),
          ),
          body: items.isEmpty
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Text(
                          'No suggestions available right now.',
                          style: TextStyle(fontSize: 14, color: kMutedInk),
                        ),
                        const SizedBox(height: 12),
                        AppActionButton(
                          label: 'Reset hidden suggestions',
                          compact: true,
                          onPressed: () {
                            widget.store.resetRecommendationFeedback();
                            showAppSnackBar(
                              context,
                              'Recommendation feedback reset.',
                            );
                          },
                        ),
                      ],
                    ),
                  ),
                )
              : GridView.builder(
                  key: ValueKey<int>(_refreshCount),
                  padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
                  itemCount: items.length,
                  gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                    crossAxisCount: 2,
                    crossAxisSpacing: 12,
                    mainAxisSpacing: 14,
                    childAspectRatio: 0.72,
                  ),
                  itemBuilder: (context, index) {
                    final RecommendationEntry entry = items[index];
                    final Color folderColor =
                        widget.store.folderById(entry.bookmark.folderId)?.color ??
                            const Color(0xFF95EAF0);
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Expanded(
                          child: BookmarkMediaCard(
                            store: widget.store,
                            bookmark: entry.bookmark,
                            accentColor: folderColor,
                            onTap: () {
                              widget.store
                                  .recordBookmarkOpened(entry.bookmark.id);
                              Navigator.of(context).push(
                                MaterialPageRoute<void>(
                                  builder: (_) => BookmarkDetailScreen(
                                    store: widget.store,
                                    bookmarkId: entry.bookmark.id,
                                  ),
                                ),
                              );
                            },
                          ),
                        ),
                        const SizedBox(height: 5),
                        Text(
                          entry.reason,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 11,
                            color: kMutedInk,
                          ),
                        ),
                        const SizedBox(height: 5),
                        Row(
                          children: [
                            Expanded(
                              child: OutlinedButton(
                                onPressed: () {
                                  widget.store
                                      .boostRecommendation(entry.bookmark);
                                  showAppSnackBar(
                                    context,
                                    'Saved preference for similar links.',
                                  );
                                },
                                style: OutlinedButton.styleFrom(
                                  foregroundColor: kNearBlack,
                                  side: BorderSide(
                                    color: kNearBlack.withValues(alpha: 0.35),
                                  ),
                                  padding:
                                      const EdgeInsets.symmetric(vertical: 4),
                                  minimumSize: const Size(0, 30),
                                  shape: const StadiumBorder(),
                                ),
                                child: const Text(
                                  'More',
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ),
                            ),
                            const SizedBox(width: 6),
                            Expanded(
                              child: OutlinedButton(
                                onPressed: () {
                                  widget.store
                                      .hideRecommendation(entry.bookmark.id);
                                  showAppSnackBar(
                                    context,
                                    'Suggestion hidden.',
                                  );
                                },
                                style: OutlinedButton.styleFrom(
                                  foregroundColor: kMutedInk,
                                  side: BorderSide(
                                    color: kNearBlack.withValues(alpha: 0.2),
                                  ),
                                  padding:
                                      const EdgeInsets.symmetric(vertical: 4),
                                  minimumSize: const Size(0, 30),
                                  shape: const StadiumBorder(),
                                ),
                                child: const Text(
                                  'Hide',
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ),
                            ),
                          ],
                        ),
                      ],
                    );
                  },
                ),
        );
      },
    );
  }
}
