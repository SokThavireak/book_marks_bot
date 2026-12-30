import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/bookmark_media_card.dart';
import '../widgets/ui_kit.dart';

class ShareLinksScreen extends StatefulWidget {
  const ShareLinksScreen({
    super.key,
    required this.store,
    this.initialFolderId,
    this.initialSelectedBookmarkIds,
  });

  final LibraryStore store;
  final String? initialFolderId;
  final Set<String>? initialSelectedBookmarkIds;

  @override
  State<ShareLinksScreen> createState() => _ShareLinksScreenState();
}

class _ShareLinksScreenState extends State<ShareLinksScreen> {
  static const String _allScope = '__all__';

  late String _selectedScope;
  final Set<String> _selectedIds = {};
  bool _includeNotes = false;
  final TextEditingController _messageController = TextEditingController();

  @override
  void initState() {
    super.initState();
    _selectedScope = widget.initialFolderId ?? _allScope;
    if (widget.initialSelectedBookmarkIds != null &&
        widget.initialSelectedBookmarkIds!.isNotEmpty) {
      _selectedIds.addAll(widget.initialSelectedBookmarkIds!);
    } else {
      final List<BookmarkItem> initial = _scopedBookmarks();
      if (initial.isNotEmpty) {
        for (final BookmarkItem b in initial.take(2)) {
          _selectedIds.add(b.id);
        }
      }
    }
    _syncMessage();
  }

  @override
  void dispose() {
    _messageController.dispose();
    super.dispose();
  }

  List<BookmarkItem> _scopedBookmarks() {
    if (_selectedScope == _allScope) {
      return widget.store.recentBookmarks;
    }
    return widget.store.bookmarksInFolder(
      _selectedScope,
      includeSubtree: true,
    );
  }

  void _syncMessage() {
    final List<BookmarkItem> selected = widget.store.bookmarks
        .where((b) => _selectedIds.contains(b.id))
        .toList();
    _messageController.text = widget.store.buildShareMessage(
      selected,
      includeNotes: _includeNotes,
    );
  }

  void _toggleBookmark(String id) {
    setState(() {
      if (_selectedIds.contains(id)) {
        _selectedIds.remove(id);
      } else {
        _selectedIds.add(id);
      }
      _syncMessage();
    });
  }

  Future<void> _copyMessage() async {
    final String text = _messageController.text.trim();
    if (text.isEmpty) {
      showAppSnackBar(context, 'Select at least one link to share.');
      return;
    }
    await Clipboard.setData(ClipboardData(text: text));
    if (mounted) showAppSnackBar(context, 'Share message copied.');
  }

  Future<void> _openShareSheet() async {
    final String text = _messageController.text.trim();
    if (text.isEmpty) {
      showAppSnackBar(context, 'Select at least one link to share.');
      return;
    }
    await widget.store.shareService.shareText(
      text,
      subject: 'Shared bookmarks',
    );
    if (mounted) showAppSnackBar(context, 'Share sheet opened.');
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.store,
      builder: (context, _) {
        final List<BookmarkItem> scoped = _scopedBookmarks();

        return ChildScreenScaffold(
          title: 'Share selected links',
          subtitle: '${_selectedIds.length} selected · tap cards to toggle',
          body: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                DropdownButtonFormField<String>(
                  initialValue: _selectedScope,
                  isExpanded: true,
                  decoration: appInputDecoration(
                    label: 'Folder',
                    hint: 'Filter by folder',
                  ),
                  dropdownColor: kWarmBackground,
                  items: [
                    const DropdownMenuItem<String>(
                      value: _allScope,
                      child: Text('All bookmarks'),
                    ),
                    ...widget.store.folders.map(
                      (f) => DropdownMenuItem<String>(
                        value: f.id,
                        child: Text(
                          widget.store.folderPath(f.id),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ),
                  ],
                  onChanged: (val) {
                    if (val != null) {
                      setState(() => _selectedScope = val);
                    }
                  },
                ),
                const SizedBox(height: 8),
                CheckboxListTile(
                  value: _includeNotes,
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  title: const Text(
                    'Include notes',
                    style: TextStyle(fontSize: 14, color: kNearBlack),
                  ),
                  activeColor: kNearBlack,
                  onChanged: (v) {
                    setState(() {
                      _includeNotes = v ?? false;
                      _syncMessage();
                    });
                  },
                ),
                const SizedBox(height: 8),
                if (scoped.isEmpty)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 10),
                    child: Text(
                      'No bookmarks in this folder.',
                      style: TextStyle(fontSize: 14, color: kMutedInk),
                    ),
                  )
                else
                  GridView.builder(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    itemCount: scoped.length,
                    gridDelegate:
                        const SliverGridDelegateWithFixedCrossAxisCount(
                      crossAxisCount: 2,
                      crossAxisSpacing: 12,
                      mainAxisSpacing: 12,
                      childAspectRatio: 1.0,
                    ),
                    itemBuilder: (context, index) {
                      final BookmarkItem bm = scoped[index];
                      final Color folderColor =
                          widget.store.folderById(bm.folderId)?.color ??
                              const Color(0xFF95EAF0);
                      return BookmarkMediaCard(
                        store: widget.store,
                        bookmark: bm,
                        accentColor: folderColor,
                        selected: _selectedIds.contains(bm.id),
                        onTap: () => _toggleBookmark(bm.id),
                      );
                    },
                  ),
                const SizedBox(height: 18),
                const Text(
                  'Editable message preview',
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w700,
                    color: kNearBlack,
                  ),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: _messageController,
                  minLines: 4,
                  maxLines: 10,
                  decoration: appInputDecoration(
                    hint: 'Tap bookmarks above to build a shareable message',
                  ),
                ),
                const SizedBox(height: 14),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    AppActionButton(
                      label: 'Copy message',
                      onPressed: _copyMessage,
                    ),
                    AppActionButton(
                      label: 'Share',
                      primary: true,
                      onPressed: _openShareSheet,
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
