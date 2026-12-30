import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/app_motion.dart';
import '../widgets/bookmark_media_card.dart';
import '../widgets/ui_kit.dart';
import 'bookmark_detail_screen.dart';
import 'recent_bookmarks_screen.dart';
import 'reminders_screen.dart';

/// Read later tab: upcoming reminders, quick summary,
/// recently saved links (square media cards), and recommendations (square media cards).
class ReadLaterTab extends StatelessWidget {
  const ReadLaterTab({super.key, required this.store});

  final LibraryStore store;

  Widget _buildSquareGrid(
    BuildContext context,
    List<BookmarkItem> bookmarks,
  ) {
    return GridView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemCount: bookmarks.length,
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        crossAxisSpacing: 12,
        mainAxisSpacing: 12,
        childAspectRatio: 1.0,
      ),
      itemBuilder: (context, index) {
        final BookmarkItem bm = bookmarks[index];
        final Color folderColor =
            store.folderById(bm.folderId)?.color ?? const Color(0xFF95EAF0);
        return BookmarkMediaCard(
          store: store,
          bookmark: bm,
          accentColor: folderColor,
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
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        final List<ReminderItem> upcoming = store.upcomingReminders;
        final List<BookmarkItem> recent = store.recentBookmarks.take(6).toList();

        return SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 14, 20, 108),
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
                'Read later',
                style: TextStyle(
                  fontSize: 34,
                  fontWeight: FontWeight.w700,
                  height: 1.12,
                  letterSpacing: -0.5,
                  color: kNearBlack,
                ),
              ),
              const SizedBox(height: 16),

              // Summary card
              MotionReveal(
                delayMs: 30,
                child: Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
                  decoration: BoxDecoration(
                    color: kWarmSurface,
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Row(
                    children: [
                      _Metric(
                          value: '${store.bookmarks.length}', label: 'Links'),
                      _Metric(
                          value: '${store.folders.length}', label: 'Folders'),
                      _Metric(
                          value: '${upcoming.length}', label: 'Scheduled'),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 18),

              SectionHeader(
                title: 'Upcoming reminders',
                actionLabel: 'New reminder',
                onAction: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => ReminderEditorScreen(store: store),
                    ),
                  );
                },
              ),
              const SizedBox(height: 6),
              if (upcoming.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 8),
                  child: Text(
                    'No scheduled reading reminders yet.',
                    style: TextStyle(fontSize: 14, color: kMutedInk),
                  ),
                )
              else
                for (final ReminderItem rem in upcoming)
                  Builder(
                    builder: (context) {
                      final BookmarkItem? bm =
                          store.bookmarkById(rem.bookmarkId);
                      if (bm == null) return const SizedBox.shrink();
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: InkWell(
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
                          borderRadius: BorderRadius.circular(12),
                          child: Container(
                            width: double.infinity,
                            padding: const EdgeInsets.all(14),
                            decoration: BoxDecoration(
                              color: kWarmSurface,
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  bm.title,
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontSize: 15,
                                    fontWeight: FontWeight.w600,
                                    color: kNearBlack,
                                  ),
                                ),
                                const SizedBox(height: 4),
                                Text(
                                  formatLocalDateTime(
                                    rem.remindAt,
                                    timezone: store.preferences.timezone,
                                  ),
                                  style: const TextStyle(
                                    fontSize: 13,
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
                        ),
                      );
                    },
                  ),
              const SizedBox(height: 8),
              AppActionButton(
                label: 'Manage all reminders',
                compact: true,
                onPressed: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => RemindersScreen(store: store),
                    ),
                  );
                },
              ),
              const SizedBox(height: 22),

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
              const SizedBox(height: 10),
              if (recent.isNotEmpty) _buildSquareGrid(context, recent),
            ],
          ),
        );
      },
    );
  }
}

class _Metric extends StatelessWidget {
  const _Metric({required this.value, required this.label});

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
