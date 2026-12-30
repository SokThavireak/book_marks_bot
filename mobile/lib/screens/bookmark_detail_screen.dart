import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/bookmark_link_preview.dart';
import '../widgets/ui_kit.dart';
import 'reminders_screen.dart';
import 'save_link_screen.dart';

class BookmarkDetailScreen extends StatelessWidget {
  const BookmarkDetailScreen({
    super.key,
    required this.store,
    required this.bookmarkId,
  });

  final LibraryStore store;
  final String bookmarkId;

  Future<void> _confirmDelete(
    BuildContext context,
    BookmarkItem bookmark,
  ) async {
    final bool? confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        backgroundColor: kWarmBackground,
        title: const Text('Delete bookmark?'),
        content: Text('Delete "${bookmark.title}" permanently?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Cancel', style: TextStyle(color: kNearBlack)),
          ),
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text(
              'Delete',
              style: TextStyle(
                color: Color(0xFFB72E32),
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ],
      ),
    );
    if (confirmed == true && context.mounted) {
      store.deleteBookmark(bookmark.id);
      Navigator.of(context).pop();
      showAppSnackBar(context, 'Bookmark deleted');
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        final BookmarkItem? bookmark = store.bookmarkById(bookmarkId);
        if (bookmark == null) {
          return const ChildScreenScaffold(
            title: 'Bookmark unavailable',
            body: Padding(
              padding: EdgeInsets.all(20),
              child: Text('This bookmark was deleted.'),
            ),
          );
        }

        final ReminderItem? activeReminder =
            store.activeReminderFor(bookmark.id);
        final String path = store.folderPath(bookmark.folderId);

        return ChildScreenScaffold(
          title: bookmark.title,
          subtitle: '${bookmark.domain} · $path',
          body: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Fast cached preview (Image / 15s Video / Website)
                BookmarkLinkPreview(
                  store: store,
                  bookmark: bookmark,
                  onOpenExternal: () async {
                    final bool ok =
                        await store.linkService.openUrl(bookmark.url);
                    if (!ok && context.mounted) {
                      showAppSnackBar(
                        context,
                        'Could not open browser for this URL.',
                      );
                    }
                  },
                ),
                const SizedBox(height: 14),

                // Metadata card
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: kWarmSurface,
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Full URL',
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                          color: kMutedInk,
                        ),
                      ),
                      const SizedBox(height: 3),
                      SelectableText(
                        bookmark.url,
                        style: const TextStyle(
                          fontSize: 13,
                          color: kNearBlack,
                        ),
                      ),
                      const SizedBox(height: 12),
                      Text(
                        'Folder: $path',
                        style: const TextStyle(fontSize: 13, color: kNearBlack),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Saved: ${formatShortDate(bookmark.createdAt)}',
                        style: const TextStyle(fontSize: 13, color: kMutedInk),
                      ),
                      if (bookmark.tags.isNotEmpty) ...[
                        const SizedBox(height: 8),
                        Text(
                          'Tags: ${bookmark.tags.map((t) => '#$t').join('  ')}',
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w500,
                            color: kNearBlack,
                          ),
                        ),
                      ],
                      if (bookmark.note.isNotEmpty) ...[
                        const SizedBox(height: 10),
                        const Text(
                          'Note',
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                            color: kMutedInk,
                          ),
                        ),
                        const SizedBox(height: 3),
                        Text(
                          bookmark.note,
                          style: const TextStyle(
                            fontSize: 14,
                            height: 1.4,
                            color: kNearBlack,
                          ),
                        ),
                      ],
                    ],
                  ),
                ),

                if (activeReminder != null) ...[
                  const SizedBox(height: 14),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: const Color(0xFF95EAF0).withValues(alpha: 0.35),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Scheduled reminder',
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                            color: kNearBlack,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          formatLocalDateTime(
                            activeReminder.remindAt,
                            timezone: store.preferences.timezone,
                          ),
                          style: const TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w600,
                            color: kNearBlack,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          activeReminder.deliverySummary,
                          style: const TextStyle(
                            fontSize: 12,
                            color: kNearBlack,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 18),

                // Actions
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    AppActionButton(
                      label: 'Open original link',
                      primary: true,
                      onPressed: () async {
                        final bool ok =
                            await store.linkService.openUrl(bookmark.url);
                        if (!ok && context.mounted) {
                          showAppSnackBar(
                            context,
                            'Could not open browser for this URL.',
                          );
                        }
                      },
                    ),
                    AppActionButton(
                      label: activeReminder != null
                          ? 'Edit reminder'
                          : 'Remind me',
                      onPressed: () {
                        Navigator.of(context).push(
                          MaterialPageRoute<void>(
                            builder: (_) => ReminderEditorScreen(
                              store: store,
                              initialBookmarkId: bookmark.id,
                            ),
                          ),
                        );
                      },
                    ),
                    AppActionButton(
                      label: 'Edit',
                      onPressed: () {
                        Navigator.of(context).push(
                          MaterialPageRoute<void>(
                            builder: (_) => SaveLinkScreen(
                              store: store,
                              editingBookmark: bookmark,
                            ),
                          ),
                        );
                      },
                    ),
                    AppActionButton(
                      label: 'Copy link',
                      onPressed: () async {
                        await Clipboard.setData(
                          ClipboardData(text: bookmark.url),
                        );
                        if (context.mounted) {
                          showAppSnackBar(context, 'Link copied');
                        }
                      },
                    ),
                    AppActionButton(
                      label: 'Delete',
                      destructive: true,
                      onPressed: () => _confirmDelete(context, bookmark),
                    ),
                  ],
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}
