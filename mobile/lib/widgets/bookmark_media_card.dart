import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../services/link_preview_service.dart';
import 'skeleton_loading.dart';
import 'ui_kit.dart';

/// Square visual preview card for a bookmark link:
/// - Streams `<head>` OpenGraph image once via [LibraryStore.fetchAndCachePreview]
///   and caches it on disk while showing a smooth [ShimmerBox] skeleton.
/// - Shows real OG/YouTube/direct images with shimmer loading frames.
/// - Falls back cleanly to a crisp site favicon on a pastel card when a site
///   has no OpenGraph banner (never uses slow third-party screenshot queues).
class BookmarkMediaCard extends StatefulWidget {
  const BookmarkMediaCard({
    super.key,
    required this.bookmark,
    required this.accentColor,
    required this.onTap,
    this.store,
    this.onLongPress,
    this.selected = false,
  });

  final BookmarkItem bookmark;
  final Color accentColor;
  final VoidCallback onTap;
  final LibraryStore? store;
  final VoidCallback? onLongPress;
  final bool selected;

  @override
  State<BookmarkMediaCard> createState() => _BookmarkMediaCardState();
}

class _BookmarkMediaCardState extends State<BookmarkMediaCard> {
  bool _fetchingPreview = false;

  @override
  void initState() {
    super.initState();
    _maybeFetchPreview();
  }

  @override
  void didUpdateWidget(covariant BookmarkMediaCard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.bookmark.id != widget.bookmark.id ||
        oldWidget.bookmark.url != widget.bookmark.url) {
      _fetchingPreview = false;
      _maybeFetchPreview();
    }
  }

  bool _needsHeadFetch(BookmarkItem bm) {
    if (widget.store == null) return false;
    if (bm.previewFetched &&
        !FastLinkPreviewService.isSlowScreenshotPlaceholder(
          bm.previewImageUrl,
        )) {
      return false;
    }
    if (FastLinkPreviewService.isExamplePlaceholderHost(bm.url)) return false;
    if (_directPreviewUrl(bm) != null) return false;
    return true;
  }

  void _maybeFetchPreview() {
    final BookmarkItem bm = widget.bookmark;
    if (!_needsHeadFetch(bm)) return;
    _fetchingPreview = true;
    Future<void>.microtask(() async {
      await widget.store?.fetchAndCachePreview(bm.id);
      if (mounted) {
        setState(() => _fetchingPreview = false);
      }
    });
  }

  bool get _isVideoLink {
    final String lowerUrl = widget.bookmark.url.toLowerCase();
    final String lowerPath = lowerUrl.split('?').first.split('#').first;
    final String lowerDomain = widget.bookmark.domain.toLowerCase();
    return lowerPath.endsWith('.mp4') ||
        lowerPath.endsWith('.mov') ||
        lowerPath.endsWith('.webm') ||
        lowerPath.endsWith('.m4v') ||
        lowerDomain.contains('youtube.com') ||
        lowerDomain.contains('youtu.be') ||
        lowerDomain.contains('tiktok.com') ||
        lowerDomain.contains('vimeo.com') ||
        lowerUrl.contains('/reel/') ||
        lowerUrl.contains('/video/');
  }

  String? _directPreviewUrl(BookmarkItem bm) {
    // 1) Persisted OG / custom preview image (ignoring legacy slow placeholders)
    if (bm.previewImageUrl != null &&
        bm.previewImageUrl!.isNotEmpty &&
        !FastLinkPreviewService.isSlowScreenshotPlaceholder(
          bm.previewImageUrl,
        )) {
      return bm.previewImageUrl;
    }
    // 2) Fast lightweight YouTube mqdefault.jpg (~12 KB)
    final String? ytThumb = FastLinkPreviewService.youtubeThumbnailUrl(bm.url);
    if (ytThumb != null) return ytThumb;

    // 3) Direct image link
    final String lower = bm.url.toLowerCase().split('?').first;
    if (lower.endsWith('.png') ||
        lower.endsWith('.jpg') ||
        lower.endsWith('.jpeg') ||
        lower.endsWith('.webp') ||
        lower.endsWith('.gif')) {
      return bm.url;
    }
    return null;
  }

  List<Color> _cardPalette() {
    final int hash = widget.bookmark.domain.hashCode.abs();
    final HSLColor base = HSLColor.fromColor(widget.accentColor);
    final double hueShift = ((hash % 5) - 2) * 14.0;
    final Color c1 = base
        .withHue((base.hue + hueShift) % 360)
        .withSaturation((base.saturation * 0.75).clamp(0.25, 0.72))
        .withLightness(0.84)
        .toColor();
    final Color c2 = base
        .withHue((base.hue + hueShift + 26) % 360)
        .withSaturation((base.saturation * 0.85).clamp(0.30, 0.78))
        .withLightness(0.72)
        .toColor();
    return [c1, c2];
  }

  @override
  Widget build(BuildContext context) {
    final BookmarkItem bookmark = widget.bookmark;
    final bool isVideo = _isVideoLink;
    final String? previewUrl = _directPreviewUrl(bookmark);
    final String? faviconUrl =
        FastLinkPreviewService.siteFaviconUrl(bookmark.domain);
    final List<Color> gradientColors = _cardPalette();
    final String badgeLetter = bookmark.domain.isNotEmpty
        ? bookmark.domain
            .replaceFirst(RegExp(r'^www\.'), '')
            .substring(0, 1)
            .toUpperCase()
        : 'B';

    return Material(
      color: Colors.transparent,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        onTap: widget.onTap,
        onLongPress: widget.onLongPress,
        borderRadius: BorderRadius.circular(18),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 180),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(18),
            border: Border.all(
              color: widget.selected
                  ? kNearBlack
                  : Colors.black.withValues(alpha: 0.08),
              width: widget.selected ? 2.4 : 1,
            ),
            boxShadow: const [
              BoxShadow(
                color: Color(0x14000000),
                blurRadius: 12,
                offset: Offset(0, 4),
              ),
            ],
          ),
          clipBehavior: Clip.antiAlias,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Upper visual image / video / website preview square area
              Expanded(
                flex: 11,
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    // Stylized pastel fallback artwork with high-res site favicon
                    _MediaFallbackArtwork(
                      colors: gradientColors,
                      badgeLetter: badgeLetter,
                      faviconUrl: faviconUrl,
                      isVideo: isVideo,
                      tag: bookmark.tags.isNotEmpty ? bookmark.tags.first : null,
                    ),

                    // Skeleton shimmer while streaming `<head>` metadata
                    if (_fetchingPreview && previewUrl == null)
                      const ShimmerBox(
                        width: double.infinity,
                        height: double.infinity,
                        borderRadius: BorderRadius.zero,
                      )
                    // Real preview image (OG image / YouTube thumb / direct image)
                    else if (previewUrl != null)
                      Image.network(
                        previewUrl,
                        fit: BoxFit.cover,
                        cacheWidth: 420,
                        frameBuilder: (context, child, frame, wasSync) {
                          if (wasSync || frame != null) {
                            return child;
                          }
                          return const ShimmerBox(
                            width: double.infinity,
                            height: double.infinity,
                            borderRadius: BorderRadius.zero,
                          );
                        },
                        errorBuilder: (context, error, stackTrace) =>
                            const SizedBox.shrink(),
                      ),

                    // Video play button overlay for video links
                    if (isVideo && !_fetchingPreview)
                      Center(
                        child: Container(
                          width: 40,
                          height: 40,
                          decoration: BoxDecoration(
                            color: Colors.black.withValues(alpha: 0.68),
                            shape: BoxShape.circle,
                            border: Border.all(
                              color: Colors.white.withValues(alpha: 0.85),
                              width: 1.4,
                            ),
                          ),
                          child: const Icon(
                            Icons.play_arrow_rounded,
                            color: Colors.white,
                            size: 24,
                          ),
                        ),
                      ),

                    // Media type pill in top-left corner
                    Positioned(
                      top: 8,
                      left: 8,
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 7,
                          vertical: 3,
                        ),
                        decoration: BoxDecoration(
                          color: Colors.black.withValues(alpha: 0.62),
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              isVideo
                                  ? Icons.videocam_rounded
                                  : Icons.public_rounded,
                              size: 11,
                              color: Colors.white,
                            ),
                            const SizedBox(width: 3),
                            Text(
                              isVideo ? 'Video' : 'Web',
                              style: const TextStyle(
                                fontSize: 10,
                                fontWeight: FontWeight.w600,
                                color: Colors.white,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),

                    if (widget.selected)
                      Positioned(
                        top: 8,
                        right: 8,
                        child: Container(
                          width: 24,
                          height: 24,
                          decoration: const BoxDecoration(
                            color: kNearBlack,
                            shape: BoxShape.circle,
                          ),
                          child: const Icon(
                            Icons.check_rounded,
                            size: 15,
                            color: Colors.white,
                          ),
                        ),
                      )
                    else if (bookmark.isPinned)
                      Positioned(
                        top: 8,
                        right: 8,
                        child: Container(
                          padding: const EdgeInsets.all(5),
                          decoration: BoxDecoration(
                            color: Colors.white.withValues(alpha: 0.9),
                            shape: BoxShape.circle,
                          ),
                          child: const Icon(
                            Icons.push_pin_rounded,
                            size: 12,
                            color: kNearBlack,
                          ),
                        ),
                      ),
                  ],
                ),
              ),

              // Compact bottom caption inside the square card
              Expanded(
                flex: 8,
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(10, 8, 10, 8),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        bookmark.title,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 13,
                          fontWeight: FontWeight.w600,
                          height: 1.2,
                          color: kNearBlack,
                        ),
                      ),
                      Text(
                        bookmark.domain.replaceFirst(RegExp(r'^www\.'), ''),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w400,
                          color: kMutedInk,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _MediaFallbackArtwork extends StatelessWidget {
  const _MediaFallbackArtwork({
    required this.colors,
    required this.badgeLetter,
    required this.faviconUrl,
    required this.isVideo,
    required this.tag,
  });

  final List<Color> colors;
  final String badgeLetter;
  final String? faviconUrl;
  final bool isVideo;
  final String? tag;

  @override
  Widget build(BuildContext context) {
    final Widget letterBadge = Text(
      badgeLetter,
      style: const TextStyle(
        fontSize: 18,
        fontWeight: FontWeight.w700,
        color: kNearBlack,
      ),
    );

    return DecoratedBox(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: colors,
        ),
      ),
      child: Stack(
        children: [
          Positioned(
            right: -14,
            bottom: -18,
            child: Container(
              width: 72,
              height: 72,
              decoration: BoxDecoration(
                color: Colors.white.withValues(alpha: 0.28),
                shape: BoxShape.circle,
              ),
            ),
          ),
          if (!isVideo)
            Center(
              child: Container(
                width: 44,
                height: 44,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.92),
                  borderRadius: BorderRadius.circular(13),
                  boxShadow: const [
                    BoxShadow(
                      color: Color(0x12000000),
                      blurRadius: 8,
                      offset: Offset(0, 2),
                    ),
                  ],
                ),
                clipBehavior: Clip.antiAlias,
                child: faviconUrl != null
                    ? Image.network(
                        faviconUrl!,
                        width: 26,
                        height: 26,
                        fit: BoxFit.contain,
                        frameBuilder: (context, child, frame, wasSync) {
                          if (wasSync || frame != null) return child;
                          return const ShimmerBox(
                            width: 26,
                            height: 26,
                            borderRadius: BorderRadius.all(Radius.circular(6)),
                          );
                        },
                        errorBuilder: (_, _, _) => letterBadge,
                      )
                    : letterBadge,
              ),
            ),
          if (tag != null && tag!.isNotEmpty)
            Positioned(
              right: 8,
              bottom: 7,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.82),
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(
                  '#$tag',
                  style: const TextStyle(
                    fontSize: 10,
                    fontWeight: FontWeight.w600,
                    color: kNearBlack,
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
