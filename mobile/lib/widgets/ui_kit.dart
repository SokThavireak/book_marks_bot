import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../models/bookmark_models.dart';
import 'app_motion.dart';

// Installed PWAs draw the actual page behind the system icons. Browsers
// with opaque toolbars use the active route's matching theme color.
extension BrowserTheme on Widget {
  Widget browserTheme(Color color) => kIsWeb
      ? AnnotatedRegion<SystemUiOverlayStyle>(
          value: SystemUiOverlayStyle(statusBarColor: color),
          child: this,
        )
      : this;
}

const Color kWarmBackground = Color(0xFFFAF0EA);
const Color kWarmSurface = Color(0xA8FFFFFF);
const Color kNearBlack = Color(0xFF111111);
const Color kMutedInk = Color(0xFF555555);
const Color kHairline = Color(0x22111111);

/// Rich soft pastel mesh gradient on top (warm peach-cream + dreamy lavender)
/// fading smoothly into crisp pure white at the bottom.
class AppMeshBackground extends StatelessWidget {
  const AppMeshBackground({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Stack(
      fit: StackFit.expand,
      children: [
        // Base vertical fade: visible soft pastel top -> pure white bottom
        const DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [
                Color(0xFFF3E2FA),
                Color(0xFFF7ECF8),
                Color(0xFFFFFFFF),
                Color(0xFFFFFFFF),
              ],
              stops: [0.0, 0.32, 0.62, 1.0],
            ),
          ),
        ),
        // Top-left warm peach-cream aura
        const DecoratedBox(
          decoration: BoxDecoration(
            gradient: RadialGradient(
              center: Alignment(-0.92, -0.82),
              radius: 0.95,
              colors: [
                Color(0xF0F9DCCB),
                Color(0x88FBE7D8),
                Color(0x00FBE7D8),
              ],
              stops: [0.0, 0.55, 1.0],
            ),
          ),
        ),
        // Top-right dreamy lavender-lilac aura
        const DecoratedBox(
          decoration: BoxDecoration(
            gradient: RadialGradient(
              center: Alignment(0.92, -0.78),
              radius: 0.98,
              colors: [
                Color(0xF0DBC0FF),
                Color(0x99E7D4FF),
                Color(0x00E7D4FF),
              ],
              stops: [0.0, 0.55, 1.0],
            ),
          ),
        ),
        // Clean pure-white transition across the lower half
        const DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [
                Color(0x00FFFFFF),
                Color(0xC8FFFFFF),
                Color(0xFFFFFFFF),
              ],
              stops: [0.38, 0.65, 0.85],
            ),
          ),
        ),
        child,
      ],
    ).browserTheme(const Color(0xFFEFD9F3));
  }
}

const List<String> _months = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
];

String formatShortDate(DateTime dt) {
  return '${_months[dt.month - 1]} ${dt.day}, ${dt.year}';
}

String formatLocalDateTime(DateTime dt, {String? timezone}) {
  final int hour12 = dt.hour % 12 == 0 ? 12 : dt.hour % 12;
  final String minute = dt.minute.toString().padLeft(2, '0');
  final String period = dt.hour < 12 ? 'AM' : 'PM';
  final String base =
      '${_months[dt.month - 1]} ${dt.day}, ${dt.year} at $hour12:$minute $period';
  if (timezone != null && timezone.isNotEmpty) {
    return '$base ($timezone)';
  }
  return base;
}

InputDecoration appInputDecoration({
  required String hint,
  String? label,
  double radius = 14,
}) {
  final OutlineInputBorder border = OutlineInputBorder(
    borderRadius: BorderRadius.circular(radius),
    borderSide: const BorderSide(color: kNearBlack, width: 1.5),
  );
  return InputDecoration(
    labelText: label,
    labelStyle: const TextStyle(fontSize: 14, color: kMutedInk),
    hintText: hint,
    hintStyle: const TextStyle(fontSize: 15, color: kMutedInk),
    filled: false,
    isDense: true,
    contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
    border: border,
    enabledBorder: border,
    focusedBorder: border,
  );
}

class AppBackButton extends StatelessWidget {
  const AppBackButton({
    super.key,
    this.label = 'Back',
    this.icon = Icons.arrow_back_ios_new_rounded,
    this.onTap,
  });

  final String label;
  final IconData icon;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: label,
      child: Material(
        color: Colors.white.withValues(alpha: 0.80),
        shape: const StadiumBorder(),
        elevation: 0,
        child: InkWell(
          onTap: onTap ?? () => Navigator.of(context).maybePop(),
          customBorder: const StadiumBorder(),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 8),
            decoration: ShapeDecoration(
              shape: StadiumBorder(
                side: BorderSide(
                  color: Colors.black.withValues(alpha: 0.10),
                  width: 1,
                ),
              ),
              shadows: const [
                BoxShadow(
                  color: Color(0x12000000),
                  blurRadius: 8,
                  offset: Offset(0, 2),
                ),
              ],
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(icon, size: 15, color: kNearBlack),
                const SizedBox(width: 6),
                Text(
                  label,
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                    color: kNearBlack,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class ChildScreenScaffold extends StatelessWidget {
  const ChildScreenScaffold({
    super.key,
    required this.title,
    this.subtitle,
    this.trailing,
    required this.body,
  });

  final String title;
  final String? subtitle;
  final Widget? trailing;
  final Widget body;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      behavior: HitTestBehavior.translucent,
      onTap: () => FocusScope.of(context).unfocus(),
      child: Scaffold(
        backgroundColor: kWarmBackground,
        body: AppMeshBackground(
          child: SafeArea(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 12, 20, 12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          const AppBackButton(),
                          ?trailing,
                        ],
                      ),
                      const SizedBox(height: 16),
                      MotionReveal(
                        delayMs: 30,
                        duration: const Duration(milliseconds: 280),
                        offset: const Offset(0, 12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              title,
                              style: const TextStyle(
                                fontSize: 28,
                                fontWeight: FontWeight.w700,
                                height: 1.15,
                                color: kNearBlack,
                              ),
                            ),
                            if (subtitle != null && subtitle!.isNotEmpty) ...[
                              const SizedBox(height: 4),
                              Text(
                                subtitle!,
                                style: const TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w400,
                                  color: kMutedInk,
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                Expanded(
                  child: MotionReveal(
                    delayMs: 70,
                    duration: const Duration(milliseconds: 300),
                    offset: const Offset(0, 14),
                    child: body,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class AppActionButton extends StatelessWidget {
  const AppActionButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.primary = false,
    this.destructive = false,
    this.compact = false,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool primary;
  final bool destructive;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final Color bg = primary
        ? kNearBlack
        : destructive
            ? const Color(0xFFB72E32)
            : Colors.transparent;
    final Color fg = (primary || destructive) ? kWarmBackground : kNearBlack;
    final Color borderColor = destructive ? const Color(0xFFB72E32) : kNearBlack;

    return OutlinedButton(
      onPressed: onPressed,
      style: OutlinedButton.styleFrom(
        backgroundColor: bg,
        foregroundColor: fg,
        side: BorderSide(color: borderColor, width: 1.4),
        shape: const StadiumBorder(),
        minimumSize: Size(0, compact ? 36 : 44),
        padding: EdgeInsets.symmetric(
          horizontal: compact ? 14 : 18,
          vertical: compact ? 6 : 10,
        ),
        textStyle: TextStyle(
          fontSize: compact ? 13 : 14,
          fontWeight: FontWeight.w600,
          fontFamily: 'Roboto',
        ),
      ),
      child: Text(label),
    );
  }
}

class SectionHeader extends StatelessWidget {
  const SectionHeader({
    super.key,
    required this.title,
    this.actionLabel,
    this.onAction,
  });

  final String title;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      crossAxisAlignment: CrossAxisAlignment.baseline,
      textBaseline: TextBaseline.alphabetic,
      children: [
        Expanded(
          child: Text(
            title,
            style: const TextStyle(
              fontSize: 17,
              fontWeight: FontWeight.w700,
              color: kNearBlack,
            ),
          ),
        ),
        if (actionLabel != null && onAction != null)
          InkWell(
            onTap: onAction,
            borderRadius: BorderRadius.circular(6),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 4, horizontal: 4),
              child: Text(
                actionLabel!,
                style: const TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w600,
                  color: kNearBlack,
                ),
              ),
            ),
          ),
      ],
    );
  }
}

class CompactBookmarkRow extends StatelessWidget {
  const CompactBookmarkRow({
    super.key,
    required this.bookmark,
    required this.folderPath,
    required this.onTap,
    this.metaLine,
    this.trailing,
  });

  final BookmarkItem bookmark;
  final String folderPath;
  final VoidCallback onTap;
  final String? metaLine;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(10),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 2),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    bookmark.title,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w600,
                      height: 1.28,
                      color: kNearBlack,
                    ),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    '${bookmark.domain} · $folderPath${bookmark.isPinned ? ' · Pinned' : ''}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w400,
                      color: kMutedInk,
                    ),
                  ),
                  if (metaLine != null && metaLine!.isNotEmpty) ...[
                    const SizedBox(height: 3),
                    Text(
                      metaLine!,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w500,
                        color: kNearBlack,
                      ),
                    ),
                  ],
                ],
              ),
            ),
            if (trailing != null) ...[
              const SizedBox(width: 10),
              trailing!,
            ],
          ],
        ),
      ),
    );
  }
}

void showAppSnackBar(BuildContext context, String message) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: kNearBlack,
        behavior: SnackBarBehavior.floating,
        margin: const EdgeInsets.fromLTRB(16, 0, 16, 76),
        duration: const Duration(seconds: 2),
      ),
    );
}
