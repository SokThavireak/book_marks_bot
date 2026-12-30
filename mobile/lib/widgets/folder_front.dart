import 'package:flutter/material.dart';

import 'ui_kit.dart';

Path buildFolderFrontPath(
  Size size, {
  required bool roundBottomCorners,
  double cornerRadius = 24.0,
  double notchWidth = 68.0,
  double notchDepth = 10.0,
}) {
  final double w = size.width;
  final double h = size.height;
  final double r = cornerRadius.clamp(0.0, w / 4);
  final double effectiveNotchWidth = notchWidth.clamp(0.0, (w - r * 2) * 0.6);
  final double halfNotch = effectiveNotchWidth / 2;
  final double centerX = w / 2;
  final double notchLeft = centerX - halfNotch;
  final double notchRight = centerX + halfNotch;
  final double curveHandle = halfNotch * 0.48;

  final Path path = Path()
    ..moveTo(0, r)
    ..quadraticBezierTo(0, 0, r, 0)
    ..lineTo(notchLeft, 0)
    ..cubicTo(
      notchLeft + curveHandle,
      0,
      centerX - curveHandle,
      notchDepth,
      centerX,
      notchDepth,
    )
    ..cubicTo(
      centerX + curveHandle,
      notchDepth,
      notchRight - curveHandle,
      0,
      notchRight,
      0,
    )
    ..lineTo(w - r, 0)
    ..quadraticBezierTo(w, 0, w, r);

  if (roundBottomCorners) {
    path
      ..lineTo(w, h - r)
      ..quadraticBezierTo(w, h, w - r, h)
      ..lineTo(r, h)
      ..quadraticBezierTo(0, h, 0, h - r);
  } else {
    path
      ..lineTo(w, h)
      ..lineTo(0, h);
  }

  path.close();
  return path;
}

Path buildFolderTopRimPath(
  Size size, {
  double cornerRadius = 24.0,
  double notchWidth = 68.0,
  double notchDepth = 10.0,
}) {
  final double w = size.width;
  final double r = cornerRadius.clamp(0.0, w / 4);
  final double effectiveNotchWidth = notchWidth.clamp(0.0, (w - r * 2) * 0.6);
  final double halfNotch = effectiveNotchWidth / 2;
  final double centerX = w / 2;
  final double notchLeft = centerX - halfNotch;
  final double notchRight = centerX + halfNotch;
  final double curveHandle = halfNotch * 0.48;

  return Path()
    ..moveTo(1.0, r)
    ..quadraticBezierTo(1.0, 1.0, r, 1.0)
    ..lineTo(notchLeft, 1.0)
    ..cubicTo(
      notchLeft + curveHandle,
      1.0,
      centerX - curveHandle,
      notchDepth + 1.0,
      centerX,
      notchDepth + 1.0,
    )
    ..cubicTo(
      centerX + curveHandle,
      notchDepth + 1.0,
      notchRight - curveHandle,
      1.0,
      notchRight,
      1.0,
    )
    ..lineTo(w - r, 1.0)
    ..quadraticBezierTo(w - 1.0, 1.0, w - 1.0, r);
}

class FolderFrontClipper extends CustomClipper<Path> {
  const FolderFrontClipper({
    required this.roundBottomCorners,
    this.cornerRadius = 24.0,
    this.notchWidth = 68.0,
    this.notchDepth = 10.0,
  });

  final bool roundBottomCorners;
  final double cornerRadius;
  final double notchWidth;
  final double notchDepth;

  @override
  Path getClip(Size size) => buildFolderFrontPath(
        size,
        roundBottomCorners: roundBottomCorners,
        cornerRadius: cornerRadius,
        notchWidth: notchWidth,
        notchDepth: notchDepth,
      );

  @override
  bool shouldReclip(covariant FolderFrontClipper oldClipper) {
    return oldClipper.roundBottomCorners != roundBottomCorners ||
        oldClipper.cornerRadius != cornerRadius ||
        oldClipper.notchWidth != notchWidth ||
        oldClipper.notchDepth != notchDepth;
  }
}

class FolderFront3DPainter extends CustomPainter {
  const FolderFront3DPainter({
    required this.baseColor,
    required this.roundBottomCorners,
  });

  final Color baseColor;
  final bool roundBottomCorners;

  Color _shiftLightness(Color color, double delta) {
    final HSLColor hsl = HSLColor.fromColor(color);
    return hsl
        .withLightness((hsl.lightness + delta).clamp(0.0, 1.0))
        .toColor();
  }

  @override
  void paint(Canvas canvas, Size size) {
    final Path bodyPath = buildFolderFrontPath(
      size,
      roundBottomCorners: roundBottomCorners,
    );

    // 1. Soft upward & ambient 3D shadow cast onto the folder behind
    final Paint shadowPaint = Paint()
      ..color = Colors.black.withValues(alpha: 0.16)
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 9.0);
    canvas.save();
    canvas.translate(0, -3.5);
    canvas.drawPath(bodyPath, shadowPaint);
    canvas.restore();

    if (roundBottomCorners) {
      final Paint bottomShadow = Paint()
        ..color = Colors.black.withValues(alpha: 0.14)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 12.0);
      canvas.save();
      canvas.translate(0, 5.0);
      canvas.drawPath(bodyPath, bottomShadow);
      canvas.restore();
    }

    // 2. 3D cardstock gradient fill (bright upper sheen -> base -> subtle bottom depth)
    final Color topHighlight = _shiftLightness(baseColor, 0.05);
    final Color bottomShade = _shiftLightness(baseColor, -0.05);
    final Paint fillPaint = Paint()
      ..shader = LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [topHighlight, baseColor, bottomShade],
        stops: const [0.0, 0.32, 1.0],
      ).createShader(Offset.zero & size);
    canvas.drawPath(bodyPath, fillPaint);

    // 3. Crisp 3D rim catchlight along top shoulders & center notch
    final Path rimPath = buildFolderTopRimPath(size);
    final Paint rimPaint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6
      ..color = Colors.white.withValues(alpha: 0.72);
    canvas.drawPath(rimPath, rimPaint);

    // 4. Subtle dark edge contour for physical cardstock thickness
    final Paint borderPaint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 0.8
      ..color = Colors.black.withValues(alpha: 0.09);
    canvas.drawPath(bodyPath, borderPaint);
  }

  @override
  bool shouldRepaint(covariant FolderFront3DPainter oldDelegate) {
    return oldDelegate.baseColor != baseColor ||
        oldDelegate.roundBottomCorners != roundBottomCorners;
  }
}

/// 3D pastel folder front with exact Library typography:
/// - Link count: 12 px FontWeight.w400 (15 px line height)
/// - Folder name: 17 px FontWeight.w600 (21 px line height)
/// - Subfolder count: 17 px FontWeight.w600
/// - Literal "folders" label: 12 px FontWeight.w400
class FolderFront extends StatelessWidget {
  const FolderFront({
    super.key,
    required this.name,
    required this.linkCount,
    required this.subfolderCount,
    required this.color,
    required this.isLast,
    required this.rightColumnWidth,
    this.onTap,
  });

  final String name;
  final int linkCount;
  final int subfolderCount;
  final Color color;
  final bool isLast;
  final double rightColumnWidth;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: onTap,
      child: CustomPaint(
        painter: FolderFront3DPainter(
          baseColor: color,
          roundBottomCorners: isLast,
        ),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(18, 18, 18, 0),
          child: Align(
            alignment: Alignment.topLeft,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '$linkCount links',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w400,
                          height: 15 / 12,
                          color: kNearBlack,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        name,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.w600,
                          height: 21 / 17,
                          color: kNearBlack,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 12),
                SizedBox(
                  width: rightColumnWidth,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '$subfolderCount',
                        maxLines: 1,
                        style: const TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.w600,
                          height: 21 / 17,
                          color: kNearBlack,
                        ),
                      ),
                      const SizedBox(height: 2),
                      const Text(
                        'folders',
                        maxLines: 1,
                        softWrap: false,
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w400,
                          height: 15 / 12,
                          color: kNearBlack,
                        ),
                      ),
                    ],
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
