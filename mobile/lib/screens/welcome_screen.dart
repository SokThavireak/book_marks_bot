import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../widgets/app_motion.dart';
import '../widgets/ui_kit.dart';
import 'auth_screens.dart';

/// Atmospheric first-launch Welcome screen featuring a luminous 3D curved
/// light-portal backdrop, bold top-left headline, bottom-left tagline,
/// pure-white "Get started" pill, and "I already have an account" link.
class WelcomeScreen extends StatefulWidget {
  const WelcomeScreen({
    super.key,
    required this.store,
  });

  final LibraryStore store;

  @override
  State<WelcomeScreen> createState() => _WelcomeScreenState();
}

class _WelcomeScreenState extends State<WelcomeScreen>
    with SingleTickerProviderStateMixin {
  late final AnimationController _pulseController;

  @override
  void initState() {
    super.initState();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 6),
    )..repeat(reverse: true);
  }

  @override
  void dispose() {
    _pulseController.dispose();
    super.dispose();
  }

  void _openGetStarted() {
    Navigator.of(context).push(
      smoothPageRoute<void>(AuthWelcomeScreen(store: widget.store)),
    );
  }

  void _openExistingAccountSignIn() {
    Navigator.of(context).push(
      smoothPageRoute<void>(
        AuthEmailFlowScreen(
          store: widget.store,
          initialMode: AuthEmailMode.signIn,
        ),
        fromBottom: true,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final bool reduceMotion = MediaQuery.disableAnimationsOf(context);

    return Scaffold(
      backgroundColor: const Color(0xFF050819),
      body: Stack(
        fit: StackFit.expand,
        children: [
          // Luminous 3D curved light-portal backdrop
          if (reduceMotion)
            const CustomPaint(
              painter: _HaloPortalPainter(phase: 0.4),
            )
          else
            AnimatedBuilder(
              animation: _pulseController,
              builder: (context, _) {
                return CustomPaint(
                  painter: _HaloPortalPainter(phase: _pulseController.value),
                );
              },
            ),

          // Foreground editorial typography & CTA
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(26, 26, 26, 22),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const MotionReveal(
                    delayMs: 20,
                    duration: Duration(milliseconds: 300),
                    offset: Offset(0, 18),
                    child: Text(
                      'Welcome to\nSmart Bookmark',
                      style: TextStyle(
                        fontSize: 38,
                        fontWeight: FontWeight.w600,
                        height: 1.08,
                        letterSpacing: -1.1,
                        color: Colors.white,
                      ),
                    ),
                  ),

                  const Spacer(),

                  MotionReveal(
                    delayMs: 70,
                    duration: const Duration(milliseconds: 300),
                    offset: const Offset(0, 16),
                    child: Text(
                      'Save links, organize folders,\nand revisit ideas in quiet focus.',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w400,
                        height: 1.4,
                        color: Colors.white.withValues(alpha: 0.84),
                      ),
                    ),
                  ),
                  const SizedBox(height: 20),

                  // Primary pure-white pill CTA: "Get started"
                  MotionReveal(
                    delayMs: 110,
                    duration: const Duration(milliseconds: 300),
                    offset: const Offset(0, 18),
                    child: SizedBox(
                      height: 56,
                      child: ElevatedButton(
                        onPressed: _openGetStarted,
                        style: ElevatedButton.styleFrom(
                          backgroundColor: Colors.white,
                          foregroundColor: const Color(0xFF0A0D18),
                          elevation: 0,
                          shape: const StadiumBorder(),
                        ),
                        child: const Text(
                          'Get started',
                          style: TextStyle(
                            fontSize: 16.5,
                            fontWeight: FontWeight.w700,
                            letterSpacing: -0.2,
                            color: Color(0xFF0A0D18),
                          ),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 14),

                  // Secondary link: "I already have an account"
                  MotionReveal(
                    delayMs: 140,
                    duration: const Duration(milliseconds: 280),
                    offset: const Offset(0, 12),
                    child: Center(
                      child: TextButton(
                        onPressed: _openExistingAccountSignIn,
                        style: TextButton.styleFrom(
                          foregroundColor: Colors.white.withValues(alpha: 0.85),
                          padding: const EdgeInsets.symmetric(
                            horizontal: 14,
                            vertical: 8,
                          ),
                        ),
                        child: Text(
                          'I already have an account',
                          style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w500,
                            color: Colors.white.withValues(alpha: 0.82),
                          ),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    ).browserTheme(const Color(0xFF050819));
  }
}

/// Sculpted iridescent dark-indigo curved petals surrounding a radiant white
/// central light portal (matching the Halo welcome aesthetic).
class _HaloPortalPainter extends CustomPainter {
  const _HaloPortalPainter({required this.phase});

  final double phase;

  @override
  void paint(Canvas canvas, Size size) {
    final Rect full = Offset.zero & size;
    final Offset center = Offset(
      size.width * 0.49,
      size.height * 0.455,
    );
    final double breathe = 1.0 + math.sin(phase * math.pi) * 0.035;

    // 1. Deep midnight-indigo base canvas
    canvas.drawRect(
      full,
      Paint()
        ..shader = const LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [
            Color(0xFF070A1D),
            Color(0xFF0F133A),
            Color(0xFF050716),
          ],
        ).createShader(full),
    );

    // 2. Central radiant white-cyan-lavender light core (shining between petals)
    final double glowRadius = size.width * 0.85 * breathe;
    canvas.drawCircle(
      center,
      glowRadius,
      Paint()
        ..shader = const RadialGradient(
          colors: [
            Color(0xFFFFFFFF),
            Color(0xFFF6F2FF),
            Color(0xD8D4B8FF),
            Color(0x886CE2FF),
            Color(0x0013194D),
          ],
          stops: [0.0, 0.16, 0.34, 0.56, 1.0],
        ).createShader(Rect.fromCircle(center: center, radius: glowRadius)),
    );

    // Helper to draw a sculpted 3D curved iridescent dome/petal around the light
    void drawSculptedPetal({
      required Offset domeCenter,
      required double radiusX,
      required double radiusY,
      required double angleRad,
      required Alignment highlightAlign,
      required Color rimCyan,
      required Color rimPink,
    }) {
      canvas.save();
      canvas.translate(domeCenter.dx, domeCenter.dy);
      canvas.rotate(angleRad);
      final Rect oval = Rect.fromCenter(
        center: Offset.zero,
        width: radiusX * 2,
        height: radiusY * 2,
      );

      // Soft outer iridescent rim glow catching the portal light
      canvas.drawOval(
        oval.inflate(14),
        Paint()
          ..shader = RadialGradient(
            center: highlightAlign,
            radius: 0.95,
            colors: [
              Colors.white.withValues(alpha: 0.90),
              rimPink.withValues(alpha: 0.55),
              rimCyan.withValues(alpha: 0.35),
              Colors.transparent,
            ],
            stops: const [0.0, 0.25, 0.55, 1.0],
          ).createShader(oval.inflate(14))
          ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 12),
      );

      // Sculpted dark velvet-cobalt 3D curved surface with vibrant edge gradient
      canvas.drawOval(
        oval,
        Paint()
          ..shader = RadialGradient(
            center: highlightAlign,
            radius: 1.05,
            colors: [
              const Color(0xFFFFFFFF),
              rimCyan,
              const Color(0xFF4737E5),
              const Color(0xFF1A1B75),
              const Color(0xFF07091C),
            ],
            stops: const [0.0, 0.10, 0.32, 0.62, 0.92],
          ).createShader(oval),
      );

      // Secondary magenta-violet refractive highlight along the rim
      canvas.drawOval(
        oval,
        Paint()
          ..shader = LinearGradient(
            begin: highlightAlign,
            end: Alignment(-highlightAlign.x, -highlightAlign.y),
            colors: [
              rimPink.withValues(alpha: 0.42),
              Colors.transparent,
            ],
            stops: const [0.0, 0.42],
          ).createShader(oval),
      );

      canvas.restore();
    }

    // 3. Four sweeping 3D curved domes framing the central white light star
    // Top-right sweeping indigo-violet arch
    drawSculptedPetal(
      domeCenter: Offset(size.width * 0.68, size.height * 0.12),
      radiusX: size.width * 0.62,
      radiusY: size.height * 0.33,
      angleRad: -0.42,
      highlightAlign: const Alignment(-0.55, 0.85),
      rimCyan: const Color(0xFF7BE8FF),
      rimPink: const Color(0xFFE7A2FF),
    );

    // Top-left sweeping violet-blue dome
    drawSculptedPetal(
      domeCenter: Offset(size.width * -0.05, size.height * 0.37),
      radiusX: size.width * 0.46,
      radiusY: size.height * 0.29,
      angleRad: -0.35,
      highlightAlign: const Alignment(0.82, 0.25),
      rimCyan: const Color(0xFF6CE5FF),
      rimPink: const Color(0xFFF3B5E8),
    );

    // Right sweeping cobalt dome
    drawSculptedPetal(
      domeCenter: Offset(size.width * 1.06, size.height * 0.38),
      radiusX: size.width * 0.50,
      radiusY: size.height * 0.28,
      angleRad: 0.38,
      highlightAlign: const Alignment(-0.82, 0.35),
      rimCyan: const Color(0xFF7CEEFF),
      rimPink: const Color(0xFFE39EFF),
    );

    // Large foreground bottom dome rising smoothly toward the portal
    drawSculptedPetal(
      domeCenter: Offset(size.width * 0.48, size.height * 0.90),
      radiusX: size.width * 0.68,
      radiusY: size.height * 0.42,
      angleRad: 0.04,
      highlightAlign: const Alignment(0.02, -0.94),
      rimCyan: const Color(0xFF72E6FF),
      rimPink: const Color(0xFFF5B6F2),
    );

    // 4. Pure-white luminous star flare in the narrow aperture between domes
    final double flareRadius = size.width * 0.26 * breathe;
    canvas.drawCircle(
      center,
      flareRadius,
      Paint()
        ..shader = const RadialGradient(
          colors: [
            Color(0xFFFFFFFF),
            Color(0xEEFFFFFF),
            Color(0x66FFE8FA),
            Color(0x00FFFFFF),
          ],
          stops: [0.0, 0.32, 0.62, 1.0],
        ).createShader(Rect.fromCircle(center: center, radius: flareRadius)),
    );

    // 5. Subtle bottom dark vignette so white text & CTA stay effortlessly legible
    canvas.drawRect(
      full,
      Paint()
        ..shader = const LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [
            Color(0x33050716),
            Color(0x00050716),
            Color(0x00050716),
            Color(0xCC040614),
            Color(0xF5040614),
          ],
          stops: [0.0, 0.22, 0.62, 0.86, 1.0],
        ).createShader(full),
    );
  }

  @override
  bool shouldRepaint(covariant _HaloPortalPainter oldDelegate) =>
      oldDelegate.phase != phase;
}
