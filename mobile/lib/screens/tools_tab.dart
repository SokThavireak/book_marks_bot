import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../widgets/app_motion.dart';
import '../widgets/ui_kit.dart';
import 'batch_save_screen.dart';
import 'new_folder_screen.dart';
import 'reminders_screen.dart';
import 'save_link_screen.dart';
import 'share_links_screen.dart';

class ToolsTab extends StatelessWidget {
  const ToolsTab({super.key, required this.store});

  final LibraryStore store;

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(20, 14, 20, 108),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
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
            'Add & tools',
            style: TextStyle(
              fontSize: 34,
              fontWeight: FontWeight.w700,
              height: 1.12,
              letterSpacing: -0.5,
              color: kNearBlack,
            ),
          ),
          const SizedBox(height: 18),
          MotionReveal(
            delayMs: 30,
            child: _ToolTile(
              title: 'Save link',
              description:
                  'Add a URL with folder, tags, note, and duplicate check.',
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => SaveLinkScreen(store: store),
                  ),
                );
              },
            ),
          ),
          MotionReveal(
            delayMs: 85,
            child: _ToolTile(
              title: 'Batch save',
              description:
                  'Paste multiple URLs at once, preview duplicates, and save together.',
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => BatchSaveScreen(store: store),
                  ),
                );
              },
            ),
          ),
          MotionReveal(
            delayMs: 140,
            child: _ToolTile(
              title: 'New folder',
              description: 'Create a new pastel root folder or subfolder.',
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => NewFolderScreen(store: store),
                  ),
                );
              },
            ),
          ),
          MotionReveal(
            delayMs: 195,
            child: _ToolTile(
              title: 'Remind me',
              description:
                  'Schedule follow-up reminders with local time and delivery status.',
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => RemindersScreen(store: store),
                  ),
                );
              },
            ),
          ),
          MotionReveal(
            delayMs: 250,
            child: _ToolTile(
              title: 'Share selected links',
              description:
                  'Pick bookmarks and build one editable Telegram-ready message.',
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => ShareLinksScreen(store: store),
                  ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

class _ToolTile extends StatelessWidget {
  const _ToolTile({
    required this.title,
    required this.description,
    required this.onTap,
  });

  final String title;
  final String description;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Container(
        width: double.infinity,
        decoration: BoxDecoration(
          color: Colors.white.withValues(alpha: 0.92),
          borderRadius: BorderRadius.circular(18),
          border: Border.all(
            color: Colors.black.withValues(alpha: 0.06),
            width: 1,
          ),
          boxShadow: const [
            BoxShadow(
              color: Color(0x0F000000),
              blurRadius: 12,
              offset: Offset(0, 4),
            ),
          ],
        ),
        child: Material(
          color: Colors.transparent,
          borderRadius: BorderRadius.circular(18),
          child: InkWell(
            onTap: onTap,
            borderRadius: BorderRadius.circular(18),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 15),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          title,
                          style: const TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w600,
                            color: kNearBlack,
                          ),
                        ),
                        const SizedBox(height: 3),
                        Text(
                          description,
                          style: const TextStyle(
                            fontSize: 13,
                            height: 1.35,
                            color: kMutedInk,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 10),
                  Icon(
                    Icons.chevron_right_rounded,
                    size: 20,
                    color: kNearBlack.withValues(alpha: 0.35),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
