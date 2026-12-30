import 'dart:async';

import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/skeleton_loading.dart';
import '../widgets/ui_kit.dart';
import 'bookmark_detail_screen.dart';
import 'new_folder_screen.dart';

class SaveLinkScreen extends StatefulWidget {
  const SaveLinkScreen({
    super.key,
    required this.store,
    this.initialFolderId,
    this.editingBookmark,
  });

  final LibraryStore store;
  final String? initialFolderId;
  final BookmarkItem? editingBookmark;

  @override
  State<SaveLinkScreen> createState() => _SaveLinkScreenState();
}

class _SaveLinkScreenState extends State<SaveLinkScreen> {
  late final TextEditingController _urlController;
  late final TextEditingController _titleController;
  late final TextEditingController _tagsController;
  late final TextEditingController _noteController;
  String? _selectedFolderId;
  bool _userPickedFolder = false;
  String? _error;
  BookmarkItem? _duplicateBookmark;

  bool _analyzing = false;
  LinkAnalysisResult? _analysis;
  Timer? _autoAnalyzeDebounce;
  String _lastAnalyzedUrl = '';

  bool get _isEditing => widget.editingBookmark != null;

  @override
  void initState() {
    super.initState();
    final BookmarkItem? edit = widget.editingBookmark;
    _urlController = TextEditingController(text: edit?.url ?? '');
    _titleController = TextEditingController(text: edit?.title ?? '');
    _tagsController =
        TextEditingController(text: edit?.tags.join(', ') ?? '');
    _noteController = TextEditingController(text: edit?.note ?? '');
    _selectedFolderId = edit?.folderId ??
        widget.initialFolderId ??
        (widget.store.rootFolders.isNotEmpty
            ? widget.store.rootFolders.first.id
            : null);
    if (widget.initialFolderId != null || _isEditing) {
      _userPickedFolder = true;
    }
  }

  @override
  void dispose() {
    _autoAnalyzeDebounce?.cancel();
    _urlController.dispose();
    _titleController.dispose();
    _tagsController.dispose();
    _noteController.dispose();
    super.dispose();
  }

  void _onUrlChanged(String value) {
    setState(() {
      _error = null;
      _duplicateBookmark = null;
    });
    _autoAnalyzeDebounce?.cancel();
    final String trimmed = value.trim();
    if (!_isEditing &&
        (trimmed.startsWith('http://') || trimmed.startsWith('https://')) &&
        trimmed.contains('.') &&
        trimmed != _lastAnalyzedUrl) {
      _autoAnalyzeDebounce = Timer(const Duration(milliseconds: 500), () {
        if (mounted && _urlController.text.trim() == trimmed) {
          _runAnalysis(autoTriggered: true);
        }
      });
    }
  }

  Future<void> _runAnalysis({bool autoTriggered = false}) async {
    final String rawUrl = _urlController.text.trim();
    if (rawUrl.isEmpty) {
      if (!autoTriggered) {
        setState(() => _error = 'Enter a URL first to analyze.');
      }
      return;
    }
    setState(() {
      _analyzing = true;
      _error = null;
    });
    try {
      final LinkAnalysisResult result = await widget.store.analyzeLink(
        rawUrl,
        currentTitle: _titleController.text,
        currentNote: _noteController.text,
      );
      if (!mounted) return;
      _lastAnalyzedUrl = rawUrl;
      setState(() {
        _analyzing = false;
        _analysis = result;
        // Auto-fill empty title
        if (_titleController.text.trim().isEmpty &&
            result.suggestedTitle.isNotEmpty) {
          _titleController.text = result.suggestedTitle;
        }
        // Auto-select top suggested folder when creating a new link
        if (!_userPickedFolder && result.suggestedFolders.isNotEmpty) {
          _selectedFolderId = result.suggestedFolders.first.folder.id;
        }
        // Auto-fill empty tags
        if (_tagsController.text.trim().isEmpty &&
            result.suggestedTags.isNotEmpty) {
          _tagsController.text = result.suggestedTags.join(', ');
        }
      });
      if (!autoTriggered) {
        showAppSnackBar(
          context,
          result.suggestedFolders.isNotEmpty
              ? 'Suggested folder: ${result.suggestedFolders.first.folder.name}'
              : 'Link analyzed',
        );
      }
    } on FormatException catch (e) {
      if (!mounted) return;
      setState(() {
        _analyzing = false;
        if (!autoTriggered) _error = e.message;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _analyzing = false;
        if (!autoTriggered) _error = 'Could not analyze this link.';
      });
    }
  }

  void _addSuggestedTag(String tag) {
    final List<String> current = _tagsController.text
        .split(',')
        .map((t) => t.trim())
        .where((t) => t.isNotEmpty)
        .toList();
    if (!current.any((t) => t.toLowerCase() == tag.toLowerCase())) {
      current.add(tag);
      setState(() => _tagsController.text = current.join(', '));
    }
  }

  void _submit() {
    final String? folderId = _selectedFolderId;
    if (folderId == null) {
      setState(() => _error = 'Choose or create a destination folder first.');
      return;
    }
    final List<String> tags = _tagsController.text
        .split(',')
        .map((t) => t.trim())
        .where((t) => t.isNotEmpty)
        .toList();

    try {
      if (_isEditing) {
        widget.store.updateBookmark(
          widget.editingBookmark!.id,
          url: _urlController.text,
          title: _titleController.text,
          folderId: folderId,
          tags: tags,
          note: _noteController.text,
        );
        Navigator.of(context).pop();
        showAppSnackBar(context, 'Bookmark updated');
        return;
      }

      final SaveBookmarkResult result = widget.store.saveBookmark(
        url: _urlController.text,
        folderId: folderId,
        title: _titleController.text,
        tags: tags,
        note: _noteController.text,
      );
      if (!result.created) {
        setState(() {
          _duplicateBookmark = result.bookmark;
          _error = 'This link is already in your bookmarks.';
        });
        return;
      }
      Navigator.of(context).pop();
      showAppSnackBar(context, 'Bookmark saved');
    } on FormatException catch (e) {
      setState(() {
        _duplicateBookmark = null;
        _error = e.message;
      });
    }
  }

  Future<void> _createNewFolderInline() async {
    final FolderItem? created = await Navigator.of(context).push<FolderItem>(
      MaterialPageRoute<FolderItem>(
        builder: (_) => NewFolderScreen(store: widget.store),
      ),
    );
    if (created != null && mounted) {
      setState(() {
        _selectedFolderId = created.id;
        _userPickedFolder = true;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.store,
      builder: (context, _) {
        final List<FolderItem> folders = widget.store.folders;
        if (_selectedFolderId != null &&
            !folders.any((f) => f.id == _selectedFolderId)) {
          _selectedFolderId = folders.isNotEmpty ? folders.first.id : null;
        }

        return ChildScreenScaffold(
          title: _isEditing ? 'Edit bookmark' : 'Save link',
          subtitle: _isEditing
              ? 'Update details or reanalyze link for smart folder & tags.'
              : 'Paste a URL to auto-analyze title, folder, and tags.',
          body: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextField(
                  controller: _urlController,
                  keyboardType: TextInputType.url,
                  autocorrect: false,
                  onChanged: _onUrlChanged,
                  decoration: appInputDecoration(
                    label: 'URL',
                    hint: 'https://example.com/article',
                  ),
                ),
                const SizedBox(height: 10),
                Align(
                  alignment: Alignment.centerLeft,
                  child: OutlinedButton.icon(
                    onPressed: _analyzing ? null : () => _runAnalysis(),
                    icon: const Icon(Icons.auto_awesome_rounded, size: 16),
                    label: Text(
                      _analyzing
                          ? 'Analyzing...'
                          : (_isEditing ? 'Reanalyze link' : 'Auto-analyze'),
                    ),
                    style: OutlinedButton.styleFrom(
                      foregroundColor: kNearBlack,
                      backgroundColor: Colors.white.withValues(alpha: 0.75),
                      side: BorderSide(
                        color: kNearBlack.withValues(alpha: 0.25),
                      ),
                      shape: const StadiumBorder(),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 8,
                      ),
                      textStyle: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        fontFamily: 'Roboto',
                      ),
                    ),
                  ),
                ),

                // Shimmer skeleton while analyzing
                if (_analyzing) ...[
                  const SizedBox(height: 12),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(14),
                    child: const WebsiteCardSkeleton(),
                  ),
                ]
                // Smart analysis suggestions card
                else if (_analysis != null) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.85),
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(
                        color: Colors.black.withValues(alpha: 0.08),
                      ),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            const Icon(
                              Icons.auto_awesome_rounded,
                              size: 15,
                              color: kNearBlack,
                            ),
                            const SizedBox(width: 6),
                            Text(
                              'Auto-analysis · ${_analysis!.mediaType}',
                              style: const TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w700,
                                color: kNearBlack,
                              ),
                            ),
                          ],
                        ),
                        if (_analysis!.suggestedFolders.isNotEmpty) ...[
                          const SizedBox(height: 8),
                          Text(
                            _analysis!.suggestedFolders.first.reason,
                            style: const TextStyle(
                              fontSize: 12,
                              color: kMutedInk,
                            ),
                          ),
                          const SizedBox(height: 8),
                          Wrap(
                            spacing: 6,
                            runSpacing: 6,
                            children: [
                              for (final FolderSuggestion s
                                  in _analysis!.suggestedFolders)
                                GestureDetector(
                                  onTap: () {
                                    setState(() {
                                      _selectedFolderId = s.folder.id;
                                      _userPickedFolder = true;
                                    });
                                  },
                                  child: Container(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 11,
                                      vertical: 6,
                                    ),
                                    decoration: BoxDecoration(
                                      color: _selectedFolderId == s.folder.id
                                          ? kNearBlack
                                          : s.folder.color
                                              .withValues(alpha: 0.55),
                                      borderRadius: BorderRadius.circular(999),
                                    ),
                                    child: Text(
                                      s.folder.name,
                                      style: TextStyle(
                                        fontSize: 12,
                                        fontWeight: FontWeight.w600,
                                        color: _selectedFolderId == s.folder.id
                                            ? Colors.white
                                            : kNearBlack,
                                      ),
                                    ),
                                  ),
                                ),
                            ],
                          ),
                        ],
                        if (_analysis!.suggestedTags.isNotEmpty) ...[
                          const SizedBox(height: 10),
                          Wrap(
                            spacing: 6,
                            runSpacing: 6,
                            children: [
                              for (final String tag in _analysis!.suggestedTags)
                                GestureDetector(
                                  onTap: () => _addSuggestedTag(tag),
                                  child: Container(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 9,
                                      vertical: 4,
                                    ),
                                    decoration: BoxDecoration(
                                      color: const Color(0xFFF3EFF6),
                                      borderRadius: BorderRadius.circular(999),
                                    ),
                                    child: Text(
                                      '#$tag',
                                      style: const TextStyle(
                                        fontSize: 11.5,
                                        fontWeight: FontWeight.w600,
                                        color: kNearBlack,
                                      ),
                                    ),
                                  ),
                                ),
                            ],
                          ),
                        ],
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 14),
                TextField(
                  controller: _titleController,
                  decoration: appInputDecoration(
                    label: 'Title (optional)',
                    hint: 'Uses domain if left empty',
                  ),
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
                      onTap: _createNewFolderInline,
                      child: const Padding(
                        padding: EdgeInsets.symmetric(vertical: 4, horizontal: 2),
                        child: Text(
                          'New folder',
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w700,
                            color: kNearBlack,
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                DropdownButtonFormField<String>(
                  initialValue: _selectedFolderId,
                  dropdownColor: kWarmBackground,
                  decoration: appInputDecoration(hint: 'Choose folder'),
                  items: [
                    for (final FolderItem f in folders)
                      DropdownMenuItem<String>(
                        value: f.id,
                        child: Text(
                          widget.store.folderPath(f.id),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                  ],
                  onChanged: (value) => setState(() {
                    _selectedFolderId = value;
                    _userPickedFolder = true;
                  }),
                ),
                const SizedBox(height: 14),
                TextField(
                  controller: _tagsController,
                  decoration: appInputDecoration(
                    label: 'Tags (optional)',
                    hint: 'flutter, tutorial, reading',
                  ),
                ),
                const SizedBox(height: 14),
                TextField(
                  controller: _noteController,
                  maxLines: 3,
                  decoration: appInputDecoration(
                    label: 'Note (optional)',
                    hint: 'Why you saved this link',
                  ),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 14),
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: kWarmSurface,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          _error!,
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                            color: Color(0xFFB72E32),
                          ),
                        ),
                        if (_duplicateBookmark != null) ...[
                          const SizedBox(height: 6),
                          Text(
                            '${_duplicateBookmark!.title} · ${widget.store.folderPath(_duplicateBookmark!.folderId)}',
                            style: const TextStyle(
                              fontSize: 13,
                              color: kNearBlack,
                            ),
                          ),
                          const SizedBox(height: 8),
                          AppActionButton(
                            label: 'Open bookmark',
                            compact: true,
                            onPressed: () {
                              Navigator.of(context).pushReplacement(
                                MaterialPageRoute<void>(
                                  builder: (_) => BookmarkDetailScreen(
                                    store: widget.store,
                                    bookmarkId: _duplicateBookmark!.id,
                                  ),
                                ),
                              );
                            },
                          ),
                        ],
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 20),
                AppActionButton(
                  label: _isEditing ? 'Save changes' : 'Save bookmark',
                  primary: true,
                  onPressed: _submit,
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}
