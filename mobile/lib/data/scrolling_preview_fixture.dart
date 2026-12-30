import '../models/bookmark_models.dart';
import 'library_store.dart';

/// Populates additional root folders onto a [LibraryStore] for scrollable
/// folder-stack previews and tests without altering the 4-folder initial seed.
///
/// The original four root folders (Research, Reading, Recipes, Travel) remain
/// first in their exact order and counts, followed by 8 additional pastel
/// folders (12 root folders total) so the stack overflows a 390x844 viewport.
void populateScrollableFolderFixture(LibraryStore store) {
  const List<({String name, int color, int links, int subfolders})> extras = [
    (name: 'Design', color: 0xFF95EAF0, links: 14, subfolders: 2),
    (name: 'Work', color: 0xFFD8C0F6, links: 11, subfolders: 3),
    (name: 'Finance', color: 0xFFDFF7A2, links: 7, subfolders: 1),
    (name: 'Health', color: 0xFFFFB79D, links: 9, subfolders: 2),
    (name: 'Music', color: 0xFF95EAF0, links: 16, subfolders: 1),
    (name: 'Podcasts', color: 0xFFD8C0F6, links: 5, subfolders: 0),
    (name: 'Code', color: 0xFFDFF7A2, links: 19, subfolders: 3),
    (name: 'Ideas', color: 0xFFFFB79D, links: 4, subfolders: 0),
  ];

  for (final extra in extras) {
    final FolderItem root = store.createFolder(
      name: extra.name,
      colorValue: extra.color,
    );
    for (int s = 1; s <= extra.subfolders; s++) {
      store.createFolder(
        name: '${extra.name} $s',
        parentId: root.id,
        colorValue: extra.color,
      );
    }
    for (int b = 1; b <= extra.links; b++) {
      final String slug = extra.name.toLowerCase();
      store.saveBookmark(
        url: 'https://example.com/$slug/item-$b',
        folderId: root.id,
        title: '${extra.name} Guide #$b',
        tags: [slug],
      );
    }
  }
}
