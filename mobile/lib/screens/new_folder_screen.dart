import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/ui_kit.dart';

class NewFolderScreen extends StatefulWidget {
  const NewFolderScreen({
    super.key,
    required this.store,
    this.initialParentId,
  });

  final LibraryStore store;
  final String? initialParentId;

  @override
  State<NewFolderScreen> createState() => _NewFolderScreenState();
}

class _NewFolderScreenState extends State<NewFolderScreen> {
  final TextEditingController _nameController = TextEditingController();
  String? _parentId;
  int _colorValue = kFolderPalette.first;
  String? _error;

  static const List<(String, int)> _colorOptions = [
    ('Aqua', 0xFF95EAF0),
    ('Lilac', 0xFFD8C0F6),
    ('Lime', 0xFFDFF7A2),
    ('Peach', 0xFFFFB79D),
  ];

  @override
  void initState() {
    super.initState();
    _parentId = widget.initialParentId;
    final FolderItem? parent = widget.store.folderById(_parentId);
    if (parent != null) {
      _colorValue = parent.colorValue;
    }
  }

  @override
  void dispose() {
    _nameController.dispose();
    super.dispose();
  }

  void _submit() {
    try {
      final FolderItem created = widget.store.createFolder(
        name: _nameController.text,
        parentId: _parentId,
        colorValue: _colorValue,
      );
      Navigator.of(context).pop(created);
      showAppSnackBar(context, 'Created folder "${created.name}"');
    } on FormatException catch (e) {
      setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final List<FolderItem> allFolders = widget.store.folders;
    return ChildScreenScaffold(
      title: widget.initialParentId != null ? 'New subfolder' : 'New folder',
      subtitle: 'Organize bookmarks into folders and nested topics.',
      body: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: _nameController,
              autofocus: true,
              onChanged: (_) => setState(() => _error = null),
              decoration: appInputDecoration(
                label: 'Folder name',
                hint: 'e.g. Design Systems',
              ),
            ),
            const SizedBox(height: 14),
            DropdownButtonFormField<String?>(
              initialValue: _parentId,
              dropdownColor: kWarmBackground,
              decoration: appInputDecoration(
                label: 'Parent folder',
                hint: 'Top level (Library)',
              ),
              items: [
                const DropdownMenuItem<String?>(
                  value: null,
                  child: Text('Top level (Library)'),
                ),
                for (final FolderItem f in allFolders)
                  DropdownMenuItem<String?>(
                    value: f.id,
                    child: Text(widget.store.folderPath(f.id)),
                  ),
              ],
              onChanged: (value) {
                setState(() {
                  _parentId = value;
                  final FolderItem? parent = widget.store.folderById(value);
                  if (parent != null) _colorValue = parent.colorValue;
                });
              },
            ),
            const SizedBox(height: 16),
            const Text(
              'Folder color',
              style: TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w600,
                color: kNearBlack,
              ),
            ),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final (String label, int hex) in _colorOptions)
                  GestureDetector(
                    onTap: () => setState(() => _colorValue = hex),
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 10,
                      ),
                      decoration: BoxDecoration(
                        color: Color(hex),
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(
                          color: _colorValue == hex
                              ? kNearBlack
                              : Colors.transparent,
                          width: 1.6,
                        ),
                      ),
                      child: Text(
                        label,
                        style: TextStyle(
                          fontSize: 13,
                          fontWeight: _colorValue == hex
                              ? FontWeight.w700
                              : FontWeight.w500,
                          color: kNearBlack,
                        ),
                      ),
                    ),
                  ),
              ],
            ),
            if (_error != null) ...[
              const SizedBox(height: 12),
              Text(
                _error!,
                style: const TextStyle(
                  fontSize: 13,
                  color: Color(0xFFB72E32),
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
            const SizedBox(height: 20),
            AppActionButton(
              label: 'Create folder',
              primary: true,
              onPressed: _submit,
            ),
          ],
        ),
      ),
    );
  }
}
