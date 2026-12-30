// URL normalization and extraction matching the Smart Bookmark backend rules.

final RegExp _urlCandidateRe = RegExp(
  r'''(?<![\w:/])https?://[^\s<>"\x00-\x1f]+''',
  caseSensitive: false,
);

final RegExp _hostLabelRe = RegExp(r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$');

class NormalizedUrl {
  const NormalizedUrl({
    required this.normalized,
    required this.domain,
  });

  final String normalized;
  final String domain;
}

/// Validates and normalizes an HTTP/HTTPS URL without contacting the host.
/// Throws [FormatException] if the URL is invalid or contains credentials.
NormalizedUrl normalizeBookmarkUrl(String raw, {int maxLength = 2048}) {
  final String value = raw.trim();
  if (value.isEmpty || value.length > maxLength) {
    throw FormatException(
      'Enter an HTTP or HTTPS URL of up to $maxLength characters.',
    );
  }
  for (int i = 0; i < value.length; i++) {
    final int unit = value.codeUnitAt(i);
    if (unit < 32 ||
        unit == 127 ||
        value[i] == ' ' ||
        value[i] == '\\' ||
        value[i] == '<' ||
        value[i] == '>' ||
        value[i] == '"') {
      throw const FormatException('URL contains invalid characters.');
    }
  }

  final Uri? parsed = Uri.tryParse(value);
  if (parsed == null ||
      (parsed.scheme.toLowerCase() != 'http' &&
          parsed.scheme.toLowerCase() != 'https') ||
      parsed.userInfo.isNotEmpty ||
      parsed.host.isEmpty) {
    throw const FormatException(
      'Enter a valid HTTP or HTTPS URL without embedded credentials.',
    );
  }

  final String scheme = parsed.scheme.toLowerCase();
  final String domain = parsed.host.toLowerCase().replaceAll(RegExp(r'\.+$'), '');
  if (domain.isEmpty || domain.length > 253) {
    throw const FormatException('Enter a valid website domain.');
  }
  final List<String> labels = domain.split('.');
  if (labels.length < 2 && domain != 'localhost') {
    throw const FormatException('Enter a valid website domain.');
  }
  for (final String label in labels) {
    if (!_hostLabelRe.hasMatch(label)) {
      throw const FormatException('Enter a valid website domain.');
    }
  }

  final bool includePort = parsed.hasPort &&
      parsed.port != 0 &&
      !((scheme == 'http' && parsed.port == 80) ||
          (scheme == 'https' && parsed.port == 443));

  final String path = parsed.path.isEmpty ? '/' : parsed.path;
  final Uri rebuilt = Uri(
    scheme: scheme,
    host: domain,
    port: includePort ? parsed.port : null,
    path: path,
    query: parsed.hasQuery ? parsed.query : null,
    fragment: parsed.hasFragment ? parsed.fragment : null,
  );
  return NormalizedUrl(normalized: rebuilt.toString(), domain: domain);
}

/// Extracts raw HTTP/HTTPS URL candidates from pasted free text or multiline input.
List<String> extractRawUrls(String text) {
  final List<String> results = [];
  for (final RegExpMatch match in _urlCandidateRe.allMatches(text)) {
    String url = match.group(0) ?? '';
    url = url.replaceAll(RegExp(r"[.,;:!?']+$"), '');
    for (final (String open, String close) in const [
      ('(', ')'),
      ('[', ']'),
      ('{', '}'),
    ]) {
      while (url.endsWith(close) &&
          close.allMatches(url).length > open.allMatches(url).length) {
        url = url.substring(0, url.length - 1);
      }
    }
    if (url.isNotEmpty) {
      results.add(url);
    }
  }
  return results;
}

/// Fallback title using the bookmark's domain when no title is provided.
String fallbackTitleForDomain(String domain) {
  return domain.replaceFirst(RegExp(r'^www\.'), '');
}
