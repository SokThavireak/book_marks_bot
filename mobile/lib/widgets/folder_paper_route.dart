import 'dart:ui';

import 'package:flutter/material.dart';

/// Custom page transition that pulls a crisp sheet of paper out of the tapped
/// folder's on-screen rect and expands it smoothly to replace the page.
/// Pressing Back reverses the animation, tucking the paper back into the folder.
class FolderPaperPageRoute<T> extends PageRouteBuilder<T> {
  FolderPaperPageRoute({
    required WidgetBuilder builder,
    required this.folderColor,
    this.sourceRect,
  }) : super(
          opaque: false,
          barrierColor: Colors.transparent,
          transitionDuration: const Duration(milliseconds: 520),
          reverseTransitionDuration: const Duration(milliseconds: 420),
          pageBuilder: (
            BuildContext context,
            Animation<double> animation,
            Animation<double> secondaryAnimation,
          ) {
            return builder(context);
          },
          transitionsBuilder: (
            BuildContext context,
            Animation<double> animation,
            Animation<double> secondaryAnimation,
            Widget child,
          ) {
            if (MediaQuery.disableAnimationsOf(context)) {
              return child;
            }
            return _FolderPaperTransition(
              animation: animation,
              folderColor: folderColor,
              sourceRect: sourceRect,
              child: child,
            );
          },
        );

  final Color folderColor;
  final Rect? sourceRect;
}

class _FolderPaperTransition extends StatelessWidget {
  const _FolderPaperTransition({
    required this.animation,
    required this.folderColor,
    required this.sourceRect,
    required this.child,
  });

  final Animation<double> animation;
  final Color folderColor;
  final Rect? sourceRect;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final Size screen = MediaQuery.sizeOf(context);
    final Rect fullRect = Offset.zero & screen;

    // Default origin near center if no source rect was measured.
    final Rect origin = sourceRect ??
        Rect.fromLTWH(24, screen.height * 0.42, screen.width - 48, 100);

    // Paper starts slightly inset inside the tapped folder opening.
    final Rect tuckedRect = Rect.fromLTRB(
      (origin.left + 16).clamp(0.0, screen.width),
      (origin.top + 8).clamp(0.0, screen.height),
      (origin.right - 16).clamp(0.0, screen.width),
      (origin.top + 110).clamp(0.0, screen.height),
    );

    // Lifted paper position: slides upward out of the folder opening before expanding.
    final double liftAmount = 74.0;
    final Rect liftedRect = Rect.fromLTRB(
      tuckedRect.left,
      (tuckedRect.top - liftAmount).clamp(24.0, screen.height - 160.0),
      tuckedRect.right,
      (tuckedRect.top - liftAmount + 170.0).clamp(160.0, screen.height),
    );

    return AnimatedBuilder(
      animation: animation,
      child: child,
      builder: (BuildContext context, Widget? pageChild) {
        final double t = animation.value;

        // Once settled at 1.0, render the full page directly with zero overhead.
        if (t >= 0.999) {
          return pageChild!;
        }

        // Phase 1 (0.0 -> 0.36): Paper slides upward out of the folder.
        final double pullT =
            Curves.easeOutCubic.transform((t / 0.36).clamp(0.0, 1.0));
        // Phase 2 (0.24 -> 1.0): Paper expands seamlessly to replace the whole screen.
        final double expandT = Curves.easeInOutCubic
            .transform(((t - 0.24) / 0.76).clamp(0.0, 1.0));

        final Rect afterPull = Rect.lerp(tuckedRect, liftedRect, pullT)!;
        final Rect currentRect = Rect.lerp(afterPull, fullRect, expandT)!;

        final double radius = lerpDouble(20.0, 0.0, expandT)!;
        final double scrimOpacity =
            (0.18 * Curves.easeOut.transform(t)).clamp(0.0, 0.18);
        final double contentOpacity = Curves.easeIn
            .transform(((t - 0.30) / 0.45).clamp(0.0, 1.0));
        final double paperAlpha =
            Curves.easeOut.transform((t / 0.12).clamp(0.0, 1.0));
        // Subtle 3D paper tilt while emerging, flattens to 0 as it expands.
        final double tilt = (1.0 - expandT) * pullT * 0.045;

        final Matrix4 perspective = Matrix4.identity()
          ..setEntry(3, 2, 0.001)
          ..rotateX(-tilt);

        return Stack(
          children: [
            // Soft dim over the folder library behind the rising paper
            Positioned.fill(
              child: IgnorePointer(
                child: ColoredBox(
                  color: Colors.black.withValues(alpha: scrimOpacity),
                ),
              ),
            ),

            // Rising & expanding paper sheet morphing into the destination screen
            Positioned.fromRect(
              rect: currentRect,
              child: Opacity(
                opacity: paperAlpha,
                child: Transform(
                  alignment: Alignment.topCenter,
                  transform: perspective,
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(radius),
                      boxShadow: [
                        BoxShadow(
                          color: Colors.black.withValues(
                            alpha: (0.20 * (1.0 - expandT)).clamp(0.0, 0.20),
                          ),
                          blurRadius: 22,
                          offset: const Offset(0, 8),
                        ),
                      ],
                    ),
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(radius),
                      child: Stack(
                        fit: StackFit.expand,
                        children: [
                          // Paper sheet surface: folder color on top fading smoothly to white
                          DecoratedBox(
                            decoration: BoxDecoration(
                              gradient: LinearGradient(
                                begin: Alignment.topCenter,
                                end: Alignment.bottomCenter,
                                colors: [
                                  folderColor,
                                  Color.lerp(folderColor, Colors.white, 0.55)!,
                                  Colors.white,
                                ],
                                stops: const [0.0, 0.36, 1.0],
                              ),
                            ),
                          ),

                          // Subtle paper ruled lines visible briefly as paper pulls out
                          if (contentOpacity < 0.95)
                            Opacity(
                              opacity: (1.0 - contentOpacity) * 0.35,
                              child: Padding(
                                padding: const EdgeInsets.fromLTRB(22, 34, 22, 16),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Container(
                                      height: 10,
                                      width: 110,
                                      decoration: BoxDecoration(
                                        color: Colors.black
                                            .withValues(alpha: 0.14),
                                        borderRadius: BorderRadius.circular(6),
                                      ),
                                    ),
                                    const SizedBox(height: 12),
                                    Container(
                                      height: 7,
                                      width: double.infinity,
                                      decoration: BoxDecoration(
                                        color: Colors.black
                                            .withValues(alpha: 0.08),
                                        borderRadius: BorderRadius.circular(4),
                                      ),
                                    ),
                                    const SizedBox(height: 8),
                                    Container(
                                      height: 7,
                                      width: 180,
                                      decoration: BoxDecoration(
                                        color: Colors.black
                                            .withValues(alpha: 0.08),
                                        borderRadius: BorderRadius.circular(4),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),

                          // Real destination page fading smoothly into the expanded paper
                          if (contentOpacity > 0.01)
                            Opacity(
                              opacity: contentOpacity,
                              child: OverflowBox(
                                minWidth: screen.width,
                                maxWidth: screen.width,
                                minHeight: screen.height,
                                maxHeight: screen.height,
                                alignment: Alignment.topCenter,
                                child: pageChild,
                              ),
                            ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}
