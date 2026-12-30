import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../services/link_preview_service.dart';
import 'skeleton_loading.dart';
import 'ui_kit.dart';

enum _LinkPreviewKind { image, video, website }

/// Fast, persistent-cached link preview card for [BookmarkDetailScreen]:
/// - Reads saved preview metadata from [BookmarkItem] in 0 ms when cached.
/// - Streams only `<head>` (<= 20 KB) once via [LibraryStore.fetchAndCachePreview]
///   and saves it to disk so subsequent opens are instant.
/// - Shares lightweight thumbnail URLs (`mqdefault.jpg` / `previewImageUrl`)
///   with [BookmarkMediaCard] for 1-frame RAM ImageCache hits.
/// - Keeps full WebView opt-in via "Live preview" with shimmer skeleton loading.
class BookmarkLinkPreview extends StatefulWidget {
  const BookmarkLinkPreview({
    super.key,
    required this.store,
    required this.bookmark,
    required this.onOpenExternal,
  });

  final LibraryStore store;
  final BookmarkItem bookmark;
  final VoidCallback onOpenExternal;

  @override
  State<BookmarkLinkPreview> createState() => _BookmarkLinkPreviewState();
}

class _BookmarkLinkPreviewState extends State<BookmarkLinkPreview> {
  static const int _maxVideoPreviewSeconds = 15;

  static final RegExp _ytRe = RegExp(
    r'(?:youtube\.com/watch\?[^#]*v=|youtu\.be/|youtube\.com/shorts/)([A-Za-z0-9_-]{11})',
    caseSensitive: false,
  );

  late _LinkPreviewKind _kind;
  String? _youtubeId;
  bool _isDirectVideoFile = false;

  // Website / OpenGraph state
  bool _ogLoading = false;
  bool _useLiveWebView = false;
  bool _webLoading = false;
  int _webProgress = 0;
  String? _webError;
  WebViewController? _webController;
  Timer? _webWatchdog;

  // 15-second video preview state
  VideoPlayerController? _videoController;
  bool _videoInitializing = false;
  bool _videoPreviewPlaying = false;
  bool _videoPreviewEnded = false;
  int _videoElapsedSec = 0;
  Timer? _previewTimer;
  String? _videoError;

  bool get _supportsWebView => !kIsWeb && WebViewPlatform.instance != null;

  bool get _isExamplePlaceholderHost =>
      FastLinkPreviewService.isExamplePlaceholderHost(widget.bookmark.url);

  @override
  void initState() {
    super.initState();
    _initForBookmark();
  }

  @override
  void didUpdateWidget(covariant BookmarkLinkPreview oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.bookmark.url != widget.bookmark.url ||
        oldWidget.bookmark.id != widget.bookmark.id) {
      _disposePlayers();
      _ogLoading = false;
      _videoError = null;
      _webError = null;
      _useLiveWebView = false;
      _initForBookmark();
    }
  }

  void _initForBookmark() {
    _classifyUrl();
    final BookmarkItem bm = widget.bookmark;
    if (!bm.previewFetched && !_isExamplePlaceholderHost) {
      if (_kind == _LinkPreviewKind.website ||
          (_kind == _LinkPreviewKind.video &&
              _youtubeId == null &&
              !_isDirectVideoFile)) {
        _loadFastPreview();
      }
    }
  }

  Future<void> _loadFastPreview() async {
    _ogLoading = true;
    final LinkPreviewData? fetched =
        await widget.store.fetchAndCachePreview(widget.bookmark.id);
    if (!mounted) return;
    setState(() {
      _ogLoading = false;
      if (fetched != null) {
        if (fetched.isImage) _kind = _LinkPreviewKind.image;
        if (fetched.isVideo) {
          _kind = _LinkPreviewKind.video;
          if (_youtubeId == null) _isDirectVideoFile = true;
        }
      }
    });
  }

  @override
  void dispose() {
    _disposePlayers();
    super.dispose();
  }

  void _disposePlayers() {
    _previewTimer?.cancel();
    _previewTimer = null;
    _webWatchdog?.cancel();
    _webWatchdog = null;
    _videoController?.dispose();
    _videoController = null;
    _webController = null;
  }

  void _classifyUrl() {
    final String url = widget.bookmark.url.trim();
    final String lowerPath = url.toLowerCase().split('?').first.split('#').first;
    final String lowerDomain = widget.bookmark.domain.toLowerCase();
    final String lowerUrl = url.toLowerCase();

    _youtubeId = _ytRe.firstMatch(url)?.group(1);
    _isDirectVideoFile = lowerPath.endsWith('.mp4') ||
        lowerPath.endsWith('.mov') ||
        lowerPath.endsWith('.webm') ||
        lowerPath.endsWith('.m4v');

    if (lowerPath.endsWith('.png') ||
        lowerPath.endsWith('.jpg') ||
        lowerPath.endsWith('.jpeg') ||
        lowerPath.endsWith('.webp') ||
        lowerPath.endsWith('.gif')) {
      _kind = _LinkPreviewKind.image;
      return;
    }

    if (_isDirectVideoFile ||
        _youtubeId != null ||
        lowerDomain.contains('youtube.com') ||
        lowerDomain.contains('youtu.be') ||
        lowerDomain.contains('tiktok.com') ||
        lowerDomain.contains('vimeo.com') ||
        lowerUrl.contains('/reel/') ||
        lowerUrl.contains('/video/')) {
      _kind = _LinkPreviewKind.video;
      return;
    }

    _kind = _LinkPreviewKind.website;
  }

  void _initWebView(String url) {
    if (!_supportsWebView) return;
    final Uri? uri = Uri.tryParse(url);
    if (uri == null) return;
    _webWatchdog?.cancel();
    _webLoading = true;
    _webProgress = 12;
    _webError = null;

    final WebViewController ctrl = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(Colors.white)
      ..setNavigationDelegate(
        NavigationDelegate(
          onPageStarted: (_) {
            if (!mounted) return;
            setState(() {
              _webLoading = true;
              _webError = null;
            });
          },
          onProgress: (int progress) {
            if (!mounted) return;
            setState(() {
              _webProgress = progress;
              if (progress >= 85) {
                _webLoading = false;
                _webWatchdog?.cancel();
              }
            });
          },
          onPageFinished: (_) {
            if (!mounted) return;
            _webWatchdog?.cancel();
            setState(() {
              _webLoading = false;
              _webProgress = 100;
            });
          },
          onWebResourceError: (WebResourceError error) {
            if (!mounted) return;
            if (error.isForMainFrame ?? true) {
              _webWatchdog?.cancel();
              setState(() {
                _webLoading = false;
                _webError = error.description.isNotEmpty
                    ? error.description
                    : 'Unable to load live preview';
                _useLiveWebView = false;
              });
            }
          },
        ),
      )
      ..loadRequest(uri);

    _webController = ctrl;

    _webWatchdog = Timer(const Duration(seconds: 10), () {
      if (!mounted) return;
      if (_webLoading && _webProgress <= 15) {
        setState(() {
          _webLoading = false;
          _webError = 'Live web preview timed out';
          _useLiveWebView = false;
        });
      }
    });
  }

  Future<void> _start15sVideoPreview() async {
    _previewTimer?.cancel();
    setState(() {
      _videoError = null;
      _videoPreviewEnded = false;
      _videoElapsedSec = 0;
    });

    if (_isDirectVideoFile) {
      setState(() => _videoInitializing = true);
      try {
        _videoController?.dispose();
        final VideoPlayerController ctrl = VideoPlayerController.networkUrl(
          Uri.parse(widget.bookmark.url),
        );
        await ctrl.initialize();
        if (!mounted) {
          ctrl.dispose();
          return;
        }
        await ctrl.seekTo(Duration.zero);
        await ctrl.play();
        setState(() {
          _videoController = ctrl;
          _videoInitializing = false;
          _videoPreviewPlaying = true;
        });
        _startPreviewCountdown();
      } catch (_) {
        if (!mounted) return;
        setState(() {
          _videoInitializing = false;
          _videoError = 'Could not load video stream. Tap Open original link.';
        });
      }
      return;
    }

    if (_supportsWebView) {
      final String embedUrl = _youtubeId != null
          ? 'https://www.youtube.com/embed/$_youtubeId?autoplay=1&start=0&end=$_maxVideoPreviewSeconds&playsinline=1&rel=0'
          : widget.bookmark.url;
      _initWebView(embedUrl);
      setState(() => _videoPreviewPlaying = true);
      _startPreviewCountdown();
    } else {
      setState(() => _videoPreviewPlaying = true);
      _startPreviewCountdown();
    }
  }

  void _startPreviewCountdown() {
    _previewTimer?.cancel();
    _previewTimer = Timer.periodic(const Duration(seconds: 1), (Timer timer) {
      if (!mounted) {
        timer.cancel();
        return;
      }
      final int next = _videoElapsedSec + 1;
      if (next >= _maxVideoPreviewSeconds) {
        timer.cancel();
        _videoController?.pause();
        setState(() {
          _videoElapsedSec = _maxVideoPreviewSeconds;
          _videoPreviewPlaying = false;
          _videoPreviewEnded = true;
          _webController = null;
        });
      } else {
        setState(() => _videoElapsedSec = next);
      }
    });
  }

  void _stopVideoPreview() {
    _previewTimer?.cancel();
    _videoController?.pause();
    setState(() {
      _videoPreviewPlaying = false;
      _webController = null;
    });
  }

  String _fmtSec(int sec) => '0:${sec.toString().padLeft(2, '0')}';

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: Colors.black.withValues(alpha: 0.08),
          width: 1,
        ),
        boxShadow: const [
          BoxShadow(
            color: Color(0x14000000),
            blurRadius: 14,
            offset: Offset(0, 4),
          ),
        ],
      ),
      child: switch (_kind) {
        _LinkPreviewKind.image => _buildImagePreview(),
        _LinkPreviewKind.video => _buildVideoPreview(),
        _LinkPreviewKind.website => _buildWebsitePreview(),
      },
    );
  }

  Widget _buildImagePreview() {
    return ClipRRect(
      borderRadius: BorderRadius.circular(17),
      child: AspectRatio(
        aspectRatio: 16 / 10,
        child: Stack(
          fit: StackFit.expand,
          children: [
            Image.network(
              widget.bookmark.url,
              fit: BoxFit.cover,
              loadingBuilder: (context, child, progress) {
                if (progress == null) return child;
                return const ShimmerBox(
                  width: double.infinity,
                  height: double.infinity,
                  borderRadius: BorderRadius.zero,
                );
              },
              errorBuilder: (context, error, stackTrace) => ColoredBox(
                color: const Color(0xFFF3EFF6),
                child: Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(
                        Icons.image_outlined,
                        size: 36,
                        color: kMutedInk,
                      ),
                      const SizedBox(height: 6),
                      Text(
                        widget.bookmark.domain,
                        style: const TextStyle(fontSize: 12, color: kMutedInk),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            const Positioned(
              top: 10,
              left: 10,
              child: _PreviewBadge(
                icon: Icons.image_outlined,
                label: 'Image preview',
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildVideoPreview() {
    // Share exact mqdefault.jpg / previewImageUrl with BookmarkMediaCard for 1-frame RAM cache hits!
    final String? thumbUrl =
        FastLinkPreviewService.youtubeThumbnailUrl(widget.bookmark.url) ??
            widget.bookmark.previewImageUrl;

    final bool showingWebView = _videoPreviewPlaying && _webController != null;

    Widget content = AspectRatio(
      aspectRatio: 16 / 9,
      child: Stack(
        fit: StackFit.expand,
        children: [
          const DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [Color(0xFF1F2333), Color(0xFF11131C)],
              ),
            ),
          ),
          if (_videoPreviewPlaying &&
              _videoController != null &&
              _videoController!.value.isInitialized)
            FittedBox(
              fit: BoxFit.cover,
              child: SizedBox(
                width: _videoController!.value.size.width,
                height: _videoController!.value.size.height,
                child: VideoPlayer(_videoController!),
              ),
            )
          else if (showingWebView)
            Stack(
              fit: StackFit.expand,
              children: [
                WebViewWidget(controller: _webController!),
                if (_webLoading) const VideoPreviewSkeleton(),
              ],
            )
          else if (thumbUrl != null)
            Image.network(
              thumbUrl,
              fit: BoxFit.cover,
              loadingBuilder: (context, child, progress) {
                if (progress == null) return child;
                return const VideoPreviewSkeleton();
              },
              errorBuilder: (context, error, stackTrace) =>
                  const SizedBox.shrink(),
            ),
          if (!_videoPreviewPlaying)
            ColoredBox(color: Colors.black.withValues(alpha: 0.34)),
          if (_videoInitializing) const VideoPreviewSkeleton(),
          Positioned(
            top: 10,
            left: 10,
            child: _PreviewBadge(
              icon: Icons.videocam_rounded,
              label: _videoPreviewPlaying
                  ? 'Preview ${_fmtSec(_videoElapsedSec)} / 0:15'
                  : '15s video preview',
            ),
          ),
          if (!_videoInitializing && !_videoPreviewPlaying)
            Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (_videoPreviewEnded) ...[
                    const Text(
                      '15s preview ended',
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        color: Colors.white,
                      ),
                    ),
                    const SizedBox(height: 10),
                  ],
                  GestureDetector(
                    onTap: _start15sVideoPreview,
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 10,
                      ),
                      decoration: BoxDecoration(
                        color: Colors.black.withValues(alpha: 0.78),
                        borderRadius: BorderRadius.circular(999),
                        border: Border.all(
                          color: Colors.white.withValues(alpha: 0.85),
                          width: 1.2,
                        ),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(
                            _videoPreviewEnded
                                ? Icons.replay_rounded
                                : Icons.play_arrow_rounded,
                            color: Colors.white,
                            size: 20,
                          ),
                          const SizedBox(width: 6),
                          Text(
                            _videoPreviewEnded ? 'Replay 15s' : 'Preview 15s',
                            style: const TextStyle(
                              fontSize: 13,
                              fontWeight: FontWeight.w600,
                              color: Colors.white,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            )
          else if (_videoPreviewPlaying)
            Positioned(
              top: 10,
              right: 10,
              child: GestureDetector(
                onTap: _stopVideoPreview,
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 5,
                  ),
                  decoration: BoxDecoration(
                    color: Colors.black.withValues(alpha: 0.68),
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: const Text(
                    'Stop',
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      color: Colors.white,
                    ),
                  ),
                ),
              ),
            ),
          if (_videoPreviewPlaying)
            Positioned(
              left: 0,
              right: 0,
              bottom: 0,
              child: LinearProgressIndicator(
                value: (_videoElapsedSec / _maxVideoPreviewSeconds)
                    .clamp(0.0, 1.0),
                minHeight: 4,
                backgroundColor: Colors.white.withValues(alpha: 0.25),
                color: const Color(0xFF95EAF0),
              ),
            ),
        ],
      ),
    );

    if (!showingWebView) {
      content = ClipRRect(
        borderRadius: BorderRadius.circular(17),
        child: content,
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        content,
        if (_videoError != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 10),
            child: Text(
              _videoError!,
              style: const TextStyle(fontSize: 12, color: Color(0xFFB72E32)),
            ),
          ),
      ],
    );
  }

  Widget _buildWebsitePreview() {
    final BookmarkItem bm = widget.bookmark;
    final String cleanDomain = bm.domain.replaceFirst(RegExp(r'^www\.'), '');
    final String faviconUrl =
        'https://www.google.com/s2/favicons?domain=$cleanDomain&sz=64';
    final String? previewImage =
        FastLinkPreviewService.isSlowScreenshotPlaceholder(bm.previewImageUrl)
            ? null
            : bm.previewImageUrl;
    final String displayTitle =
        (bm.previewTitle != null && bm.previewTitle!.isNotEmpty)
            ? bm.previewTitle!
            : bm.title;
    final String displayDesc =
        (bm.previewDescription != null && bm.previewDescription!.isNotEmpty)
            ? bm.previewDescription!
            : (bm.note.isNotEmpty
                ? bm.note
                : 'Website preview · $cleanDomain');

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
          decoration: BoxDecoration(
            color: const Color(0xFFF6F3FA),
            borderRadius: const BorderRadius.vertical(top: Radius.circular(17)),
            border: Border(
              bottom: BorderSide(
                color: Colors.black.withValues(alpha: 0.06),
              ),
            ),
          ),
          child: Row(
            children: [
              const Icon(Icons.public_rounded, size: 15, color: kNearBlack),
              const SizedBox(width: 7),
              Expanded(
                child: Text(
                  cleanDomain,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: kNearBlack,
                  ),
                ),
              ),
              if (_supportsWebView && !_isExamplePlaceholderHost)
                GestureDetector(
                  onTap: () {
                    setState(() {
                      _useLiveWebView = !_useLiveWebView;
                      if (_useLiveWebView) {
                        _initWebView(bm.url);
                      }
                    });
                  },
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 4,
                    ),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(
                        color: Colors.black.withValues(alpha: 0.12),
                      ),
                    ),
                    child: Text(
                      _useLiveWebView ? 'Card view' : 'Live preview',
                      style: const TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w600,
                        color: kNearBlack,
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),

        if (_useLiveWebView && _webController != null)
          SizedBox(
            height: 270,
            child: Stack(
              children: [
                WebViewWidget(
                  controller: _webController!,
                  gestureRecognizers: {
                    Factory<VerticalDragGestureRecognizer>(
                      () => VerticalDragGestureRecognizer(),
                    ),
                  },
                ),
                if (_webLoading)
                  const Positioned.fill(child: LiveWebPageSkeleton()),
                if (_webLoading)
                  Positioned(
                    top: 0,
                    left: 0,
                    right: 0,
                    child: LinearProgressIndicator(
                      value: (_webProgress / 100.0).clamp(0.08, 1.0),
                      minHeight: 3,
                      backgroundColor: Colors.transparent,
                      color: kNearBlack,
                    ),
                  ),
              ],
            ),
          )
        else if (_ogLoading)
          const ClipRRect(
            borderRadius: BorderRadius.vertical(bottom: Radius.circular(17)),
            child: WebsiteCardSkeleton(),
          )
        else
          ClipRRect(
            borderRadius:
                const BorderRadius.vertical(bottom: Radius.circular(17)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (previewImage != null && previewImage.isNotEmpty)
                  AspectRatio(
                    aspectRatio: 16 / 9,
                    child: Image.network(
                      previewImage,
                      fit: BoxFit.cover,
                      frameBuilder: (context, child, frame, wasSync) {
                        if (wasSync || frame != null) return child;
                        return const ShimmerBox(
                          width: double.infinity,
                          height: double.infinity,
                          borderRadius: BorderRadius.zero,
                        );
                      },
                      errorBuilder: (context, error, stackTrace) =>
                          const SizedBox.shrink(),
                    ),
                  ),
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: const BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: [
                        Color(0xFFF6ECF8),
                        Color(0xFFEAF4FB),
                      ],
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Container(
                            width: 44,
                            height: 44,
                            alignment: Alignment.center,
                            decoration: BoxDecoration(
                              color: Colors.white,
                              borderRadius: BorderRadius.circular(12),
                              boxShadow: const [
                                BoxShadow(
                                  color: Color(0x12000000),
                                  blurRadius: 8,
                                  offset: Offset(0, 2),
                                ),
                              ],
                            ),
                            clipBehavior: Clip.antiAlias,
                            child: _isExamplePlaceholderHost
                                ? Text(
                                    cleanDomain.isNotEmpty
                                        ? cleanDomain
                                            .substring(0, 1)
                                            .toUpperCase()
                                        : 'W',
                                    style: const TextStyle(
                                      fontSize: 20,
                                      fontWeight: FontWeight.w700,
                                      color: kNearBlack,
                                    ),
                                  )
                                : Image.network(
                                    faviconUrl,
                                    width: 26,
                                    height: 26,
                                    loadingBuilder: (c, child, p) => p == null
                                        ? child
                                        : const ShimmerBox(
                                            width: 26,
                                            height: 26,
                                            borderRadius: BorderRadius.all(
                                              Radius.circular(6),
                                            ),
                                          ),
                                    errorBuilder: (c, e, s) => Text(
                                      cleanDomain.isNotEmpty
                                          ? cleanDomain
                                              .substring(0, 1)
                                              .toUpperCase()
                                          : 'W',
                                      style: const TextStyle(
                                        fontSize: 20,
                                        fontWeight: FontWeight.w700,
                                        color: kNearBlack,
                                      ),
                                    ),
                                  ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  displayTitle,
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.w700,
                                    color: kNearBlack,
                                  ),
                                ),
                                const SizedBox(height: 3),
                                Text(
                                  displayDesc,
                                  maxLines: 3,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontSize: 12,
                                    color: kMutedInk,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      if (_webError != null) ...[
                        const SizedBox(height: 10),
                        Text(
                          '$_webError · Tap Live preview to retry.',
                          style: const TextStyle(
                            fontSize: 11.5,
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
      ],
    );
  }
}

class _PreviewBadge extends StatelessWidget {
  const _PreviewBadge({required this.icon, required this.label});

  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
      decoration: BoxDecoration(
        color: Colors.black.withValues(alpha: 0.68),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: Colors.white),
          const SizedBox(width: 5),
          Text(
            label,
            style: const TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w600,
              color: Colors.white,
            ),
          ),
        ],
      ),
    );
  }
}
