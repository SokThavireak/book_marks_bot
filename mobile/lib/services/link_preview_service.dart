import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

class LinkPreviewData {
  const LinkPreviewData({
    this.title,
    this.description,
    this.imageUrl,
    this.isImage = false,
    this.isVideo = false,
  });

  final String? title;
  final String? description;
  final String? imageUrl;
  final bool isImage;
  final bool isVideo;

  bool get hasAny =>
      (title != null && title!.isNotEmpty) ||
      (description != null && description!.isNotEmpty) ||
      (imageUrl != null && imageUrl!.isNotEmpty);
}

abstract class LinkPreviewFetcher {
  Future<LinkPreviewData?> fetch(String url);
}

/// High-speed streaming `<head>`-only link preview fetcher:
/// - Resolves YouTube (`mqdefault.jpg` ~12 KB) and direct image/video URLs
///   instantly with zero HTML download.
/// - Streams at most 20 KB of HTML and closes the socket as soon as `</head>`
///   arrives (~3-5x faster than downloading full pages).
/// - Deduplicates in-flight requests and caches results in memory.
class FastLinkPreviewService implements LinkPreviewFetcher {
  FastLinkPreviewService({http.Client? client})
      : _client = client ?? http.Client();

  final http.Client _client;
  static const int _maxHeadBytes = 20 * 1024; // 20 KB cap

  static final Map<String, LinkPreviewData> _memCache = {};
  static final Map<String, Future<LinkPreviewData?>> _inFlight = {};

  static final RegExp _ytRe = RegExp(
    r'(?:youtube\.com/watch\?[^#]*v=|youtu\.be/|youtube\.com/shorts/)([A-Za-z0-9_-]{11})',
    caseSensitive: false,
  );

  static String? youtubeThumbnailUrl(String url) {
    final RegExpMatch? match = _ytRe.firstMatch(url);
    if (match == null) return null;
    // mqdefault.jpg (320x180, ~12 KB) loads ~3x faster than hqdefault/maxres
    return 'https://img.youtube.com/vi/${match.group(1)}/mqdefault.jpg';
  }

  /// High-res site favicon URL for real (non-placeholder) domains.
  static String? siteFaviconUrl(String domain) {
    final String clean = domain.trim().replaceFirst(RegExp(r'^www\.'), '');
    if (clean.isEmpty || isExamplePlaceholderHost('https://$clean')) {
      return null;
    }
    return 'https://www.google.com/s2/favicons?domain=${Uri.encodeQueryComponent(clean)}&sz=128';
  }

  /// Detects legacy slow WordPress mshots URLs so persisted state can purge them.
  static bool isSlowScreenshotPlaceholder(String? url) {
    if (url == null || url.isEmpty) return false;
    return url.contains('s0.wp.com/mshots');
  }

  static bool isExamplePlaceholderHost(String url) {
    final String host = (Uri.tryParse(url)?.host ?? '').toLowerCase();
    return host.isEmpty ||
        host == 'example.com' ||
        host.endsWith('.example.com') ||
        host == 'example.org' ||
        host.endsWith('.example.org') ||
        host.endsWith('.example.io');
  }

  static LinkPreviewData? cachedFor(String url) => _memCache[url];

  @override
  Future<LinkPreviewData?> fetch(String url) {
    final String trimmed = url.trim();
    if (trimmed.isEmpty || isExamplePlaceholderHost(trimmed)) {
      return Future<LinkPreviewData?>.value(null);
    }
    if (_memCache.containsKey(trimmed)) {
      return Future<LinkPreviewData?>.value(_memCache[trimmed]);
    }
    final String? ytThumb = youtubeThumbnailUrl(trimmed);
    if (ytThumb != null) {
      final LinkPreviewData data = LinkPreviewData(
        imageUrl: ytThumb,
        isVideo: true,
      );
      _memCache[trimmed] = data;
      return Future<LinkPreviewData?>.value(data);
    }

    final String lowerPath =
        trimmed.toLowerCase().split('?').first.split('#').first;
    if (lowerPath.endsWith('.png') ||
        lowerPath.endsWith('.jpg') ||
        lowerPath.endsWith('.jpeg') ||
        lowerPath.endsWith('.webp') ||
        lowerPath.endsWith('.gif')) {
      final LinkPreviewData data = LinkPreviewData(
        imageUrl: trimmed,
        isImage: true,
      );
      _memCache[trimmed] = data;
      return Future<LinkPreviewData?>.value(data);
    }
    if (lowerPath.endsWith('.mp4') ||
        lowerPath.endsWith('.mov') ||
        lowerPath.endsWith('.webm') ||
        lowerPath.endsWith('.m4v')) {
      const LinkPreviewData data = LinkPreviewData(isVideo: true);
      _memCache[trimmed] = data;
      return Future<LinkPreviewData?>.value(data);
    }

    return _inFlight.putIfAbsent(trimmed, () async {
      try {
        final LinkPreviewData? result = await _streamHeadOnly(trimmed);
        if (result != null) {
          _memCache[trimmed] = result;
        }
        return result;
      } finally {
        _inFlight.remove(trimmed);
      }
    });
  }

  Future<LinkPreviewData?> _streamHeadOnly(String url) async {
    final Uri? uri = Uri.tryParse(url);
    if (uri == null || (uri.scheme != 'http' && uri.scheme != 'https')) {
      return null;
    }

    StreamSubscription<List<int>>? sub;
    try {
      final http.Request req = http.Request('GET', uri)
        ..headers.addAll(const {
          'User-Agent':
              'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120.0 Mobile Safari/537.36',
          'Accept': 'text/html,application/xhtml+xml,image/*',
          'Accept-Encoding': 'identity',
        });

      final http.StreamedResponse response =
          await _client.send(req).timeout(const Duration(seconds: 3));
      if (response.statusCode >= 400) {
        return null;
      }

      final String contentType =
          (response.headers['content-type'] ?? '').toLowerCase();
      if (contentType.startsWith('image/')) {
        return LinkPreviewData(imageUrl: url, isImage: true);
      }
      if (contentType.startsWith('video/')) {
        return const LinkPreviewData(isVideo: true);
      }

      // Stream only until `</head>` or `_maxHeadBytes` (20 KB), then abort immediately!
      final BytesBuilder buffer = BytesBuilder(copy: false);
      final Completer<String> done = Completer<String>();
      sub = response.stream.listen(
        (List<int> chunk) {
          if (done.isCompleted) return;
          final int remaining = _maxHeadBytes - buffer.length;
          if (remaining > 0) {
            buffer.add(
              chunk.length <= remaining ? chunk : chunk.sublist(0, remaining),
            );
          }
          final String current =
              utf8.decode(buffer.toBytes(), allowMalformed: true);
          if (buffer.length >= _maxHeadBytes ||
              current.toLowerCase().contains('</head>')) {
            sub?.cancel();
            if (!done.isCompleted) done.complete(current);
          }
        },
        onDone: () {
          if (!done.isCompleted) {
            done.complete(utf8.decode(buffer.toBytes(), allowMalformed: true));
          }
        },
        onError: (_) {
          if (!done.isCompleted) done.complete('');
        },
        cancelOnError: true,
      );

      final String headHtml = await done.future.timeout(
        const Duration(milliseconds: 2800),
        onTimeout: () {
          sub?.cancel();
          return utf8.decode(buffer.toBytes(), allowMalformed: true);
        },
      );
      if (headHtml.isEmpty) return null;

      return _parseHeadMetadata(headHtml, uri);
    } catch (_) {
      await sub?.cancel();
      return null;
    }
  }

  LinkPreviewData _parseHeadMetadata(String html, Uri uri) {
    String? pickMeta(String prop) {
      final RegExp re1 = RegExp(
        '''<meta[^>]+(?:property|name)=["']$prop["'][^>]+content=["']([^"']+)["']''',
        caseSensitive: false,
      );
      final RegExp re2 = RegExp(
        '''<meta[^>]+content=["']([^"']+)["'][^>]+(?:property|name)=["']$prop["']''',
        caseSensitive: false,
      );
      final String? raw =
          re1.firstMatch(html)?.group(1) ?? re2.firstMatch(html)?.group(1);
      return raw?.trim();
    }

    String? pickTitleTag() {
      final RegExp re = RegExp(
        r'<title[^>]*>([^<]+)</title>',
        caseSensitive: false,
      );
      return re.firstMatch(html)?.group(1)?.trim();
    }

    String? imageUrl = pickMeta('og:image') ??
        pickMeta('og:image:secure_url') ??
        pickMeta('twitter:image') ??
        pickMeta('twitter:image:src');
    if (imageUrl != null && imageUrl.isNotEmpty) {
      if (imageUrl.startsWith('//')) {
        imageUrl = '${uri.scheme}:$imageUrl';
      } else if (imageUrl.startsWith('/')) {
        imageUrl = '${uri.scheme}://${uri.host}$imageUrl';
      } else if (!imageUrl.startsWith('http://') &&
          !imageUrl.startsWith('https://')) {
        imageUrl = uri.resolve(imageUrl).toString();
      }
    }

    final String? desc = pickMeta('og:description') ?? pickMeta('description');
    final String? title = pickMeta('og:title') ?? pickTitleTag();

    return LinkPreviewData(
      title: title,
      description: desc,
      imageUrl: (imageUrl != null && imageUrl.isNotEmpty) ? imageUrl : null,
    );
  }
}
