import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';

import '../models/bookmark_models.dart';
import 'folder_front.dart';
import 'ui_kit.dart';

const int kMaxVisibleFolders = 8;

/// 3D stacked file-folder drawer capped at [kMaxVisibleFolders] visible fronts
/// at once, stretching to fill the bottom of the screen.
///
/// Interactive behaviors:
/// - Scrolling smoothly animates folder 1 out the top while folder 9+ glides in
///   from the bottom with 3D perspective depth.
/// - Moving the mouse over a folder, scrolling the mouse wheel over it, or
///   touching/dragging across folders on mobile/emulator smoothly dips that
///   folder down slightly and slides a white paper sheet out from inside it
///   showing how many links and subfolders are inside.
/// - Tapping any folder pulls a full paper sheet out to open that folder.
class AnimatedFolderStack extends StatefulWidget {
  const AnimatedFolderStack({
    super.key,
    required this.folders,
    required this.linkCountBuilder,
    required this.subfolderCountBuilder,
    required this.onFolderTap,
    this.controller,
    this.horizontalPadding = 12.0,
  });

  final List<FolderItem> folders;
  final int Function(FolderItem folder) linkCountBuilder;
  final int Function(FolderItem folder) subfolderCountBuilder;
  final void Function(FolderItem folder, Rect? sourceRect) onFolderTap;
  final ScrollController? controller;
  final double horizontalPadding;

  @override
  State<AnimatedFolderStack> createState() => _AnimatedFolderStackState();
}

class _AnimatedFolderStackState extends State<AnimatedFolderStack> {
  ScrollController? _internalController;
  String? _peekedFolderId;
  Timer? _autoClearTimer;

  ScrollController get _controller =>
      widget.controller ?? (_internalController ??= ScrollController());

  @override
  void didUpdateWidget(covariant AnimatedFolderStack oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.controller == null && widget.controller != null) {
      _internalController?.dispose();
      _internalController = null;
    }
    if (_peekedFolderId != null &&
        !widget.folders.any((f) => f.id == _peekedFolderId)) {
      _peekedFolderId = null;
    }
  }

  @override
  void dispose() {
    _autoClearTimer?.cancel();
    _internalController?.dispose();
    super.dispose();
  }

  void _setPeeked(String? id, {Duration? autoClearAfter}) {
    _autoClearTimer?.cancel();
    if (_peekedFolderId != id) {
      setState(() => _peekedFolderId = id);
    }
    if (id != null && autoClearAfter != null) {
      _autoClearTimer = Timer(autoClearAfter, () {
        if (mounted && _peekedFolderId == id) {
          setState(() => _peekedFolderId = null);
        }
      });
    }
  }

  String? _folderIdAtY({
    required double localY,
    required double step,
    required double floatIndex,
    required int count,
  }) {
    if (count == 0 || step <= 0) return null;
    final double adjustedY = localY - 6.0;
    if (adjustedY < 0) return null;
    // Check from front-most visible slot backward so front folders win hit tests.
    final int slot = (adjustedY / step).floor().clamp(0, kMaxVisibleFolders - 1);
    final int idx = (floatIndex + slot).floor().clamp(0, count - 1);
    return widget.folders[idx].id;
  }

  @override
  Widget build(BuildContext context) {
    final int count = widget.folders.length;
    if (count == 0) {
      return const Padding(
        padding: EdgeInsets.symmetric(horizontal: 20, vertical: 16),
        child: Text(
          'No matching folders',
          style: TextStyle(fontSize: 15, color: Color(0xFF555555)),
        ),
      );
    }

    final TextScaler textScaler = MediaQuery.textScalerOf(context);
    final double upperLineHeight = textScaler.scale(15.0);
    final double lowerLineHeight = textScaler.scale(21.0);
    final double defaultStep = math
        .max(70.0, (18.0 + upperLineHeight + 2.0 + lowerLineHeight + 16.0))
        .ceilToDouble();
    final double rightColumnWidth =
        math.max(48.0, textScaler.scale(48.0)).ceilToDouble();
    final int visibleSlots = math.min(count, kMaxVisibleFolders);
    final int extraFolders = math.max(0, count - kMaxVisibleFolders);
    final bool reduceMotion = MediaQuery.disableAnimationsOf(context);
    final double bottomSafeInset = MediaQuery.paddingOf(context).bottom;

    final int peekedIndex = _peekedFolderId == null
        ? -1
        : widget.folders.indexWhere((f) => f.id == _peekedFolderId);

    return LayoutBuilder(
      builder: (BuildContext context, BoxConstraints constraints) {
        final double viewportHeight = constraints.maxHeight.isFinite
            ? constraints.maxHeight
            : visibleSlots * defaultStep + 140.0;
        const double bottomMargin = 8.0;
        final double usableHeight =
            math.max(180.0, viewportHeight - bottomMargin);
        // Reserve space for the floating curved bottom menu + Android gesture
        // bar so the 8th folder's title ("Shopping" / "Health") always sits
        // cleanly above the menu with breathing room.
        final double minLastHeight = bottomSafeInset + 166.0;

        // Fit up to 8 folders cleanly inside the available viewport height,
        // and stretch the front-most folder to fill cleanly down to the bottom.
        final double step = visibleSlots <= 1
            ? defaultStep
            : math.min(
                defaultStep,
                math.max(
                  52.0,
                  (usableHeight - minLastHeight) / (visibleSlots - 1),
                ),
              );
        const double overlap = 32.0;
        final double standardFrontHeight = step + overlap;
        final double lastFrontHeight = math.max(
          standardFrontHeight,
          usableHeight - (visibleSlots - 1) * step,
        );

        final double maxScrollExtent = extraFolders * step;
        final bool canScroll = maxScrollExtent > 0.0;

        double currentFloatIndex() {
          if (!_controller.hasClients || step <= 0) return 0.0;
          return _controller.offset.clamp(0.0, maxScrollExtent) / step;
        }

        return Padding(
          padding: EdgeInsets.symmetric(horizontal: widget.horizontalPadding),
          child: MouseRegion(
            onExit: (_) => _setPeeked(null),
            child: Listener(
              behavior: HitTestBehavior.translucent,
              onPointerHover: (PointerHoverEvent event) {
                final String? hit = _folderIdAtY(
                  localY: event.localPosition.dy,
                  step: step,
                  floatIndex: currentFloatIndex(),
                  count: count,
                );
                _setPeeked(hit);
              },
              onPointerSignal: (PointerSignalEvent event) {
                if (event is PointerScrollEvent) {
                  final String? hit = _folderIdAtY(
                    localY: event.localPosition.dy,
                    step: step,
                    floatIndex: currentFloatIndex(),
                    count: count,
                  );
                  _setPeeked(
                    hit,
                    autoClearAfter: const Duration(milliseconds: 1200),
                  );
                }
              },
              onPointerDown: (PointerDownEvent event) {
                final String? hit = _folderIdAtY(
                  localY: event.localPosition.dy,
                  step: step,
                  floatIndex: currentFloatIndex(),
                  count: count,
                );
                _setPeeked(hit);
              },
              onPointerMove: (PointerMoveEvent event) {
                final String? hit = _folderIdAtY(
                  localY: event.localPosition.dy,
                  step: step,
                  floatIndex: currentFloatIndex(),
                  count: count,
                );
                _setPeeked(hit);
              },
              onPointerUp: (PointerUpEvent event) {
                if (event.kind != PointerDeviceKind.mouse) {
                  _setPeeked(
                    _peekedFolderId,
                    autoClearAfter: const Duration(milliseconds: 900),
                  );
                }
              },
              onPointerCancel: (_) => _setPeeked(null),
              child: Scrollable(
                controller: _controller,
                axisDirection: AxisDirection.down,
                physics: canScroll
                    ? const BouncingScrollPhysics(
                        parent: AlwaysScrollableScrollPhysics(),
                      )
                    : const NeverScrollableScrollPhysics(),
                viewportBuilder:
                    (BuildContext context, ViewportOffset position) {
                  return _FolderViewportMetrics(
                    offset: position,
                    maxScrollExtent: maxScrollExtent,
                    child: ClipRect(
                      child: AnimatedBuilder(
                        animation: position,
                        builder: (BuildContext context, _) {
                          final double rawOffset = position.hasPixels
                              ? position.pixels.clamp(0.0, maxScrollExtent)
                              : 0.0;
                          final double floatIndex =
                              step > 0 ? rawOffset / step : 0.0;

                          final List<Widget> visibleWidgets = <Widget>[
                            const Positioned.fill(
                              child: ColoredBox(color: Colors.transparent),
                            ),
                          ];

                          for (int i = 0; i < count; i++) {
                            final double rel = i - floatIndex;
                            if (rel <= -0.95 ||
                                rel >= kMaxVisibleFolders - 0.02) {
                              continue;
                            }

                            final bool isFrontMostSlot = i == count - 1 ||
                                rel >= kMaxVisibleFolders - 1.5;
                            final bool isPeeked =
                                i == peekedIndex && !reduceMotion;

                            double opacity = 1.0;
                            double top = rel * step;
                            double depthScale = 1.0;
                            double tiltX = 0.0;

                            if (reduceMotion) {
                              top = rel * step;
                              opacity = 1.0;
                              depthScale = 1.0;
                              tiltX = 0.0;
                            } else if (rel < 0.0) {
                              final double t = (-rel).clamp(0.0, 1.0);
                              opacity = (1.0 - t * 1.25).clamp(0.0, 1.0);
                              top = rel * step * 0.72;
                              depthScale = 0.945 - t * 0.05;
                              tiltX = 0.09 + t * 0.08;
                            } else if (rel > kMaxVisibleFolders - 1) {
                              final double t = (rel - (kMaxVisibleFolders - 1))
                                  .clamp(0.0, 1.0);
                              opacity = (1.0 - t).clamp(0.0, 1.0);
                              top = (kMaxVisibleFolders - 1) * step +
                                  t * (step * 1.15);
                              depthScale = 1.0 + t * 0.02;
                              tiltX = 0.02;
                            } else {
                              final double depthFrac = visibleSlots <= 1
                                  ? 1.0
                                  : (rel / (visibleSlots - 1)).clamp(0.0, 1.0);
                              depthScale = 0.945 + depthFrac * 0.055;
                              tiltX = (1.0 - depthFrac) * 0.06;
                            }

                            // Subtle downward slide when hovering/touching/scrolling on a folder
                            // so the folder dips slightly and the white paper peeks out inside it.
                            double peekShift = 0.0;
                            if (!reduceMotion && peekedIndex >= 0) {
                              final bool topMostPeeked =
                                  (peekedIndex - floatIndex) < 0.4;
                              if (i == peekedIndex) {
                                peekShift = topMostPeeked ? 30.0 : 14.0;
                              } else if (i > peekedIndex) {
                                peekShift = topMostPeeked ? 34.0 : 22.0;
                              }
                            }

                            final double height = isFrontMostSlot
                                ? lastFrontHeight
                                : standardFrontHeight;
                            final Matrix4 transform = Matrix4.identity()
                              ..setEntry(3, 2, 0.0012)
                              ..rotateX(tiltX)
                              ..scaleByDouble(depthScale, depthScale, 1.0, 1.0);

                            final FolderItem folder = widget.folders[i];
                            final int linkCount =
                                widget.linkCountBuilder(folder);
                            final int subfolderCount =
                                widget.subfolderCountBuilder(folder);

                            visibleWidgets.add(
                              Positioned(
                                key: ValueKey<String>('slot_${folder.id}'),
                                top: top + 6.0,
                                left: 0,
                                right: 0,
                                height: height,
                                child: TweenAnimationBuilder<double>(
                                  duration: const Duration(milliseconds: 220),
                                  curve: Curves.easeOutCubic,
                                  tween: Tween<double>(end: peekShift),
                                  builder: (context, animatedShift, child) {
                                    return Transform.translate(
                                      offset: Offset(0, animatedShift),
                                      child: child,
                                    );
                                  },
                                  child: Opacity(
                                    opacity: opacity,
                                    child: Transform(
                                      alignment: Alignment.topCenter,
                                      transform: transform,
                                      child: MouseRegion(
                                        cursor: SystemMouseCursors.click,
                                        child: Stack(
                                          clipBehavior: Clip.none,
                                          children: [
                                            // Peeking white paper sheet tucked inside the folder
                                            PeekingPaperSheet(
                                              visible: isPeeked,
                                              linkCount: linkCount,
                                              subfolderCount: subfolderCount,
                                              accentColor: folder.color,
                                            ),
                                            // 3D folder front sitting in front of the paper sheet
                                            Builder(
                                              builder:
                                                  (BuildContext itemContext) {
                                                return FolderFront(
                                                  key: ValueKey<String>(
                                                    folder.id,
                                                  ),
                                                  name: folder.name,
                                                  linkCount: linkCount,
                                                  subfolderCount:
                                                      subfolderCount,
                                                  color: folder.color,
                                                  isLast: isFrontMostSlot,
                                                  rightColumnWidth:
                                                      rightColumnWidth,
                                                  onTap: () {
                                                    _setPeeked(null);
                                                    Rect? rect;
                                                    final RenderObject? ro =
                                                        itemContext
                                                            .findRenderObject();
                                                    if (ro is RenderBox &&
                                                        ro.hasSize) {
                                                      final Offset pos =
                                                          ro.localToGlobal(
                                                        Offset.zero,
                                                      );
                                                      rect = pos & ro.size;
                                                    }
                                                    widget.onFolderTap(
                                                      folder,
                                                      rect,
                                                    );
                                                  },
                                                );
                                              },
                                            ),
                                          ],
                                        ),
                                      ),
                                    ),
                                  ),
                                ),
                              ),
                            );
                          }

                          return SizedBox.expand(
                            child: Stack(
                              clipBehavior: Clip.none,
                              children: visibleWidgets,
                            ),
                          );
                        },
                      ),
                    ),
                  );
                },
              ),
            ),
          ),
        );
      },
    );
  }
}

/// Crisp white paper sheet that smoothly slides up from inside a hovered/peeked
/// folder to summarize how many links and subfolders are stored inside.
class PeekingPaperSheet extends StatelessWidget {
  const PeekingPaperSheet({
    super.key,
    required this.visible,
    required this.linkCount,
    required this.subfolderCount,
    required this.accentColor,
  });

  final bool visible;
  final int linkCount;
  final int subfolderCount;
  final Color accentColor;

  @override
  Widget build(BuildContext context) {
    final String linksLabel = '$linkCount ${linkCount == 1 ? 'link' : 'links'}';
    final String foldersLabel =
        '$subfolderCount ${subfolderCount == 1 ? 'folder' : 'folders'}';

    return AnimatedPositioned(
      duration: const Duration(milliseconds: 240),
      curve: Curves.easeOutBack,
      top: visible ? -30.0 : 10.0,
      left: 16.0,
      right: 16.0,
      height: 54.0,
      child: IgnorePointer(
        child: AnimatedOpacity(
          duration: const Duration(milliseconds: 170),
          curve: Curves.easeOut,
          opacity: visible ? 1.0 : 0.0,
          child: DecoratedBox(
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [
                  Color(0xFFFFFFFF),
                  Color(0xFFFAF7F4),
                ],
              ),
              borderRadius: const BorderRadius.vertical(
                top: Radius.circular(14),
                bottom: Radius.circular(6),
              ),
              border: Border.all(
                color: Colors.black.withValues(alpha: 0.08),
                width: 0.9,
              ),
              boxShadow: const [
                BoxShadow(
                  color: Color(0x1E000000),
                  blurRadius: 10,
                  offset: Offset(0, -2),
                ),
              ],
            ),
            child: Padding(
              padding: const EdgeInsets.fromLTRB(14, 7, 14, 14),
              child: Align(
                alignment: Alignment.topLeft,
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 7,
                      height: 7,
                      decoration: BoxDecoration(
                        color: accentColor,
                        shape: BoxShape.circle,
                        border: Border.all(
                          color: Colors.black.withValues(alpha: 0.15),
                          width: 0.6,
                        ),
                      ),
                    ),
                    const SizedBox(width: 7),
                    Flexible(
                      child: Text(
                        '$linksLabel · $foldersLabel inside',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                          color: kNearBlack,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _FolderViewportMetrics extends SingleChildRenderObjectWidget {
  const _FolderViewportMetrics({
    required this.offset,
    required this.maxScrollExtent,
    required super.child,
  });

  final ViewportOffset offset;
  final double maxScrollExtent;

  @override
  _RenderFolderViewportMetrics createRenderObject(BuildContext context) {
    return _RenderFolderViewportMetrics(offset, maxScrollExtent);
  }

  @override
  void updateRenderObject(
    BuildContext context,
    covariant _RenderFolderViewportMetrics renderObject,
  ) {
    renderObject
      ..offset = offset
      ..maxScrollExtent = maxScrollExtent;
  }
}

class _RenderFolderViewportMetrics extends RenderProxyBox {
  _RenderFolderViewportMetrics(this._offset, this._maxScrollExtent);

  ViewportOffset _offset;
  set offset(ViewportOffset value) {
    if (_offset == value) return;
    _offset = value;
    markNeedsLayout();
  }

  double _maxScrollExtent;
  set maxScrollExtent(double value) {
    if (_maxScrollExtent == value) return;
    _maxScrollExtent = value;
    markNeedsLayout();
  }

  @override
  void performLayout() {
    super.performLayout();
    _offset.applyViewportDimension(size.height);
    _offset.applyContentDimensions(0.0, _maxScrollExtent);
  }
}
