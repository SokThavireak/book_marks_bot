import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/paginated_bookmark_grid.dart';
import '../widgets/ui_kit.dart';
import 'bookmark_detail_screen.dart';

class RecentBookmarksScreen extends StatelessWidget {
  const RecentBookmarksScreen({super.key, required this.store});

  final LibraryStore store;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        final List<BookmarkItem> items = store.recentBookmarks;
        return ChildScreenScaffold(
          title: 'Recently saved',
          subtitle: '${items.length} bookmarks · newest first',
          body: items.isEmpty
              ? const Padding(
                  padding: EdgeInsets.all(20),
                  child: Text(
                    'No bookmarks saved yet.',
                    style: TextStyle(fontSize: 15, color: kMutedInk),
                  ),
                )
              : PaginatedBookmarkScrollView(
                  store: store,
                  bookmarks: items,
                  resetKey: 'recent_screen',
                  padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
                  onTap: (BookmarkItem bm) {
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
        );
      },
    );
  }
}
