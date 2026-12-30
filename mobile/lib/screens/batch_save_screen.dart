import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/ui_kit.dart';
import 'new_folder_screen.dart';

class BatchSaveScreen extends StatefulWidget {
  const BatchSaveScreen({
    super.key,
    required this.store,
    this.initialFolderId,
  });

  final LibraryStore store;
  final String? initialFolderId;

  @override
  State<BatchSaveScreen> createState() => _BatchSaveScreenState();
}

class _BatchSaveScreenState extends State<BatchSaveScreen> {
  final TextEditingController _inputController = TextEditingController();
  late String _selectedFolderId;
  List<BatchPreviewItem> _preview = const [];
  BatchSaveSummary? _summary;
  bool _hasPreviewed = false;

  @override
  void initState() {
    super.initState();
    _selectedFolderId = widget.initialFolderId ??
        (widget.store.rootFolders.isNotEmpty
            ? widget.store.rootFolders.first.id
            : '');
  }

  @override
  void dispose() {
    _inputController.dispose();
    super.dispose();
  }

  void _runPreview() {
    setState(() {
      _preview = widget.store.previewBatch(_inputController.text);
      _hasPreviewed = true;
      _summary = null;
    });
  }

  void _saveBatch() {
    if (_selectedFolderId.isEmpty) {
      showAppSnackBar(context, 'Create or select a folder first.');
      return;
    }
    final BatchSaveSummary result = widget.store.commitBatch(
      _inputController.text,
      folderId: _selectedFolderId,
    );
    setState(() {
      _summary = result;
      _preview = widget.store.previewBatch(_inputController.text);
      _hasPreviewed = true;
    });
    showAppSnackBar(context, result.message);
  }

  Future<void> _createNewFolder() async {
    final FolderItem? created = await Navigator.of(context).push<FolderItem>(
      MaterialPageRoute<FolderItem>(
        builder: (_) => NewFolderScreen(store: widget.store),
      ),
    );
    if (created != null && mounted) {
      setState(() => _selectedFolderId = created.id);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.store,
      builder: (context, _) {
        final List<FolderItem> folders = widget.store.folders;
        if (folders.isNotEmpty &&
            !folders.any((f) => f.id == _selectedFolderId)) {
          _selectedFolderId = folders.first.id;
        }
        final int newCount = _preview.where((e) => e.isValidNew).length;
        final int dupCount = _preview.where((e) => e.isDuplicate).length;
        final int invCount = _preview.where((e) => e.isInvalid).length;

        return ChildScreenScaffold(
          title: 'Batch save',
          subtitle: 'Paste multiple URLs or a message with several links',
          body: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextField(
                  controller: _inputController,
                  minLines: 4,
                  maxLines: 8,
                  keyboardType: TextInputType.multiline,
                  decoration: appInputDecoration(
                    label: 'Links or pasted message',
                    hint: 'https://flutter.dev\nhttps://dart.dev',
                  ),
                  onChanged: (_) {
                    setState(() {
                      if (_hasPreviewed || _summary != null) {
                        _preview = widget.store.previewBatch(
                          _inputController.text,
                        );
                      }
                    });
                  },
                ),
                const SizedBox(height: 14),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Destination folder',
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        color: kNearBlack,
                      ),
                    ),
                    InkWell(
                      onTap: _createNewFolder,
                      child: const Padding(
                        padding: EdgeInsets.symmetric(vertical: 4, horizontal: 2),
                        child: Text(
                          'New folder',
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                            color: kNearBlack,
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                if (folders.isNotEmpty)
                  DropdownButtonFormField<String>(
                    initialValue: _selectedFolderId,
                    decoration: appInputDecoration(hint: 'Select folder'),
                    dropdownColor: kWarmBackground,
                    items: folders
                        .map(
                          (f) => DropdownMenuItem<String>(
                            value: f.id,
                            child: Text(
                              widget.store.folderPath(f.id),
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        )
                        .toList(),
                    onChanged: (val) {
                      if (val != null) setState(() => _selectedFolderId = val);
                    },
                  ),
                const SizedBox(height: 14),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    AppActionButton(
                      label: 'Preview links',
                      onPressed: _runPreview,
                    ),
                    AppActionButton(
                      label: 'Save new links',
                      primary: true,
                      onPressed: _inputController.text.trim().isEmpty
                          ? null
                          : _saveBatch,
                    ),
                  ],
                ),
                if (_summary != null) ...[
                  const SizedBox(height: 16),
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: kWarmSurface,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: kNearBlack, width: 1.2),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Batch summary',
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w700,
                            color: kNearBlack,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          _summary!.message,
                          style: const TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w600,
                            color: kNearBlack,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                if (_hasPreviewed) ...[
                  const SizedBox(height: 18),
                  Text(
                    'Preview · $newCount new · $dupCount already saved · $invCount invalid',
                    style: const TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: kNearBlack,
                    ),
                  ),
                  const SizedBox(height: 8),
                  if (_preview.isEmpty)
                    const Text(
                      'No links found in the pasted text.',
                      style: TextStyle(fontSize: 14, color: kMutedInk),
                    )
                  else
                    for (final BatchPreviewItem item in _preview)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 6),
                        child: Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: kWarmSurface,
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                item.rawUrl,
                                style: const TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w600,
                                  color: kNearBlack,
                                ),
                              ),
                              const SizedBox(height: 3),
                              Text(
                                item.isInvalid
                                    ? 'Invalid · ${item.error}'
                                    : item.isDuplicate
                                        ? 'Already in your bookmarks (${widget.store.folderPath(item.existingBookmark!.folderId)})'
                                        : 'Ready to save · ${item.domain}',
                                style: const TextStyle(
                                  fontSize: 12,
                                  color: kMutedInk,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                ],
              ],
            ),
          ),
        );
      },
    );
  }
}
