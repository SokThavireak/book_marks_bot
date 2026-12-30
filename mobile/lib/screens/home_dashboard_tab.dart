import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/ui_kit.dart';
import 'batch_save_screen.dart';
import 'bookmark_detail_screen.dart';
import 'new_folder_screen.dart';
import 'recent_bookmarks_screen.dart';
import 'recommendations_screen.dart';
import 'reminders_screen.dart';
import 'save_link_screen.dart';

class HomeDashboardTab extends StatelessWidget {
  const HomeDashboardTab({super.key, required this.store});

  final LibraryStore store;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        final List<BookmarkItem> recent = store.recentBookmarks.take(5).toList();
        final List<ReminderItem> upcoming = store.upcomingReminders;
        final List<RecommendationEntry> recs = store.recommendations(limit: 3);

        return SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 14, 20, 28),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Smart Bookmark',
                style: TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                  height: 1.2,
                  color: kNearBlack,
                ),
              ),
              const SizedBox(height: 14),
              const Text(
                'Dashboard',
                style: TextStyle(
                  fontSize: 34,
                  fontWeight: FontWeight.w700,
                  height: 1.12,
                  letterSpacing: -0.5,
                  color: kNearBlack,
                ),
              ),
              const SizedBox(height: 18),

              // Compact summary derived directly from stored records
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
                decoration: BoxDecoration(
                  color: kWarmSurface,
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Row(
                  children: [
                    _SummaryMetric(
                      value: '${store.bookmarks.length}',
                      label: 'Bookmarks',
                    ),
                    _SummaryMetric(
                      value: '${store.folders.length}',
                      label: 'Folders',
                    ),
                    _SummaryMetric(
                      value: '${upcoming.length}',
                      label: 'Reminders',
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 18),

              // Quick actions
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  AppActionButton(
                    label: 'Save link',
                    primary: true,
                    compact: true,
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => SaveLinkScreen(store: store),
                        ),
                      );
                    },
                  ),
                  AppActionButton(
                    label: 'Batch save',
                    compact: true,
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => BatchSaveScreen(store: store),
                        ),
                      );
                    },
                  ),
                  AppActionButton(
                    label: 'New folder',
                    compact: true,
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => NewFolderScreen(store: store),
                        ),
                      );
                    },
                  ),
                ],
              ),
              const SizedBox(height: 24),

              // Recently saved (5 newest)
              SectionHeader(
                title: 'Recently saved',
                actionLabel: 'View all',
                onAction: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => RecentBookmarksScreen(store: store),
                    ),
                  );
                },
              ),
              const SizedBox(height: 6),
              if (recent.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 8),
                  child: Text(
                    'No bookmarks saved yet. Tap Save link above to add one.',
                    style: TextStyle(fontSize: 14, color: kMutedInk),
                  ),
                )
              else
                for (final BookmarkItem bm in recent)
                  CompactBookmarkRow(
                    bookmark: bm,
                    folderPath: store.folderPath(bm.folderId),
                    onTap: () {
                      store.recordBookmarkOpened(bm.id);
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => BookmarkDetailScreen(
                            store: store,
                            bookmarkId: bm.id,
                          ),
                        ),
                      );
                    },
                  ),
              const SizedBox(height: 22),

              // Upcoming reminders
              SectionHeader(
                title: 'Upcoming reminders',
                actionLabel: 'Manage',
                onAction: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => RemindersScreen(store: store),
                    ),
                  );
                },
              ),
              const SizedBox(height: 6),
              if (upcoming.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 8),
                  child: Text(
                    'No upcoming reminders scheduled.',
                    style: TextStyle(fontSize: 14, color: kMutedInk),
                  ),
                )
              else
                for (final ReminderItem rem in upcoming.take(4))
                  Builder(
                    builder: (context) {
                      final BookmarkItem? bm = store.bookmarkById(rem.bookmarkId);
                      if (bm == null) return const SizedBox.shrink();
                      return InkWell(
                        onTap: () {
                          Navigator.of(context).push(
                            MaterialPageRoute<void>(
                              builder: (_) => ReminderEditorScreen(
                                store: store,
                                initialBookmarkId: bm.id,
                              ),
                            ),
                          );
                        },
                        borderRadius: BorderRadius.circular(10),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(vertical: 9),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                bm.title,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  fontSize: 15,
                                  fontWeight: FontWeight.w600,
                                  color: kNearBlack,
                                ),
                              ),
                              const SizedBox(height: 2),
                              Text(
                                formatLocalDateTime(
                                  rem.remindAt,
                                  timezone: store.preferences.timezone,
                                ),
                                style: const TextStyle(
                                  fontSize: 12,
                                  fontWeight: FontWeight.w500,
                                  color: kNearBlack,
                                ),
                              ),
                              const SizedBox(height: 2),
                              Text(
                                rem.deliverySummary,
                                style: const TextStyle(
                                  fontSize: 12,
                                  color: kMutedInk,
                                ),
                              ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
              const SizedBox(height: 22),

              // Recommended for you (up to 3)
              SectionHeader(
                title: 'Recommended for you',
                actionLabel: 'View all',
                onAction: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => RecommendationsScreen(store: store),
                    ),
                  );
                },
              ),
              const SizedBox(height: 6),
              if (recs.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 8),
                  child: Text(
                    'No suggestions available right now.',
                    style: TextStyle(fontSize: 14, color: kMutedInk),
                  ),
                )
              else
                for (final RecommendationEntry entry in recs)
                  CompactBookmarkRow(
                    bookmark: entry.bookmark,
                    folderPath: store.folderPath(entry.bookmark.folderId),
                    metaLine: entry.reason,
                    onTap: () {
                      store.recordBookmarkOpened(entry.bookmark.id);
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => BookmarkDetailScreen(
                            store: store,
                            bookmarkId: entry.bookmark.id,
                          ),
                        ),
                      );
                    },
                  ),
            ],
          ),
        );
      },
    );
  }
}

class _SummaryMetric extends StatelessWidget {
  const _SummaryMetric({required this.value, required this.label});

  final String value;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            value,
            style: const TextStyle(
              fontSize: 22,
              fontWeight: FontWeight.w700,
              color: kNearBlack,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            label,
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w400,
              color: kMutedInk,
            ),
          ),
        ],
      ),
    );
  }
}
