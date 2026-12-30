import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import 'app_motion.dart';
import 'bookmark_media_card.dart';
import 'skeleton_loading.dart';
import 'ui_kit.dart';

/// Default page size for bookmark grids: show 6 first, load 6 more on scroll.
const int kBookmarkPageSize = 6;

/// Scrollable 2-column bookmark grid that shows [pageSize] (6) cards initially
/// and loads [pageSize] (6) more with shimmer skeleton cards as the user scrolls
/// to the bottom.
class PaginatedBookmarkScrollView extends StatefulWidget {
  const PaginatedBookmarkScrollView({
    super.key,
    required this.store,
    required this.bookmarks,
    required this.onTap,
    this.pageSize = kBookmarkPageSize,
    this.padding = const EdgeInsets.fromLTRB(20, 4, 20, 108),
    this.gridHorizontalInset = 0,
    this.header,
    this.emptyWidget,
    this.accentColorBuilder,
    this.isSelected,
    this.onLongPress,
    this.resetKey,
  });

  final LibraryStore store;
  final List<BookmarkItem> bookmarks;
  final void Function(BookmarkItem bookmark) onTap;
  final int pageSize;
  final EdgeInsetsGeometry padding;
  final double gridHorizontalInset;
  final Widget? header;
  final Widget? emptyWidget;
  final Color Function(BookmarkItem bookmark)? accentColorBuilder;
  final bool Function(BookmarkItem bookmark)? isSelected;
  final void Function(BookmarkItem bookmark)? onLongPress;
  final Object? resetKey;

  @override
  State<PaginatedBookmarkScrollView> createState() =>
      _PaginatedBookmarkScrollViewState();
}

class _PaginatedBookmarkScrollViewState
    extends State<PaginatedBookmarkScrollView> {
  final ScrollController _scrollController = ScrollController();
  late int _visibleCount;
  bool _loadingMore = false;
  Timer? _loadTimer;

  @override
  void initState() {
    super.initState();
    _visibleCount = math.min(widget.pageSize, widget.bookmarks.length);
  }

  @override
  void didUpdateWidget(covariant PaginatedBookmarkScrollView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.resetKey != widget.resetKey) {
      _loadTimer?.cancel();
      _loadingMore = false;
      _visibleCount = math.min(widget.pageSize, widget.bookmarks.length);
      if (_scrollController.hasClients) {
        _scrollController.jumpTo(0);
      }
      return;
    }
    if (widget.bookmarks.length < _visibleCount) {
      _visibleCount = widget.bookmarks.length;
    } else if (_visibleCount < widget.pageSize &&
        widget.bookmarks.length > _visibleCount) {
      _visibleCount = math.min(widget.pageSize, widget.bookmarks.length);
    }
  }

  @override
  void dispose() {
    _loadTimer?.cancel();
    _scrollController.dispose();
    super.dispose();
  }

  bool get _hasMore => _visibleCount < widget.bookmarks.length;

  void _triggerLoadMore() {
    if (_loadingMore || !_hasMore) return;
    setState(() => _loadingMore = true);
    _loadTimer?.cancel();
    _loadTimer = Timer(const Duration(milliseconds: 320), () {
      if (!mounted) return;
      setState(() {
        _visibleCount = math.min(
          _visibleCount + widget.pageSize,
          widget.bookmarks.length,
        );
        _loadingMore = false;
      });
    });
  }

  bool _onScrollNotification(ScrollNotification notification) {
    if (!_hasMore || _loadingMore) return false;
    final ScrollMetrics metrics = notification.metrics;
    if (notification is OverscrollNotification && notification.overscroll > 0) {
      _triggerLoadMore();
      return false;
    }
    if (notification is ScrollUpdateNotification) {
      final bool movingDown = (notification.scrollDelta ?? 0) > 0;
      if (movingDown &&
          metrics.maxScrollExtent > 0 &&
          metrics.pixels >= metrics.maxScrollExtent - 140) {
        _triggerLoadMore();
      }
    }
    return false;
  }

  @override
  Widget build(BuildContext context) {
    final int total = widget.bookmarks.length;
    final int shown = math.min(_visibleCount, total);
    final int remaining = math.max(0, total - shown);
    final int nextBatch = math.min(widget.pageSize, remaining);
    final int skeletonCount = _loadingMore ? math.min(2, nextBatch) : 0;

    return NotificationListener<ScrollNotification>(
      onNotification: _onScrollNotification,
      child: SingleChildScrollView(
        controller: _scrollController,
        physics: const AlwaysScrollableScrollPhysics(),
        padding: widget.padding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (widget.header != null) widget.header!,
            if (total == 0)
              if (widget.emptyWidget != null)
                widget.emptyWidget!
              else
                const SizedBox.shrink()
            else
              Padding(
                padding: EdgeInsets.symmetric(
                  horizontal: widget.gridHorizontalInset,
                ),
                child: Column(
                  children: [
                    GridView.builder(
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      itemCount: shown + skeletonCount,
                      gridDelegate:
                          const SliverGridDelegateWithFixedCrossAxisCount(
                        crossAxisCount: 2,
                        crossAxisSpacing: 12,
                        mainAxisSpacing: 12,
                        childAspectRatio: 1.0,
                      ),
                      itemBuilder: (context, index) {
                        if (index >= shown) {
                          return const BookmarkCardSkeleton();
                        }
                        final BookmarkItem bm = widget.bookmarks[index];
                        final Color folderColor =
                            widget.accentColorBuilder?.call(bm) ??
                                widget.store.folderById(bm.folderId)?.color ??
                                const Color(0xFF95EAF0);
                        final bool selected =
                            widget.isSelected?.call(bm) ?? false;
                        return MotionReveal(
                          key: ValueKey<String>('grid_${bm.id}'),
                          delayMs: (index % widget.pageSize) * 42,
                          duration: const Duration(milliseconds: 280),
                          offset: const Offset(0, 14),
                          child: BookmarkMediaCard(
                            store: widget.store,
                            bookmark: bm,
                            accentColor: folderColor,
                            selected: selected,
                            onLongPress: widget.onLongPress != null
                                ? () => widget.onLongPress!(bm)
                                : null,
                            onTap: () => widget.onTap(bm),
                          ),
                        );
                      },
                    ),
                    if (_loadingMore || _hasMore) ...[
                      const SizedBox(height: 14),
                      Center(
                        child: GestureDetector(
                          onTap: _loadingMore ? null : _triggerLoadMore,
                          child: Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 14,
                              vertical: 8,
                            ),
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.88),
                              borderRadius: BorderRadius.circular(999),
                              border: Border.all(
                                color: Colors.black.withValues(alpha: 0.08),
                              ),
                            ),
                            child: Text(
                              _loadingMore
                                  ? 'Loading $nextBatch more...'
                                  : 'Showing $shown of $total · Scroll for $nextBatch more',
                              style: const TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w600,
                                color: kMutedInk,
                              ),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}
