import 'dart:async';

import 'package:flutter/material.dart';

/// Global smooth slide + subtle scale + parallax fade page transition for every
/// [MaterialPageRoute] in the app (both coming in and going out).
class AppPageTransitionsBuilder extends PageTransitionsBuilder {
  const AppPageTransitionsBuilder();

  @override
  Widget buildTransitions<T>(
    PageRoute<T> route,
    BuildContext context,
    Animation<double> animation,
    Animation<double> secondaryAnimation,
    Widget child,
  ) {
    if (MediaQuery.disableAnimationsOf(context)) {
      return child;
    }

    final CurvedAnimation enterCurve = CurvedAnimation(
      parent: animation,
      curve: Curves.easeOutCubic,
      reverseCurve: Curves.easeInCubic,
    );
    final CurvedAnimation exitCurve = CurvedAnimation(
      parent: secondaryAnimation,
      curve: Curves.easeOutCubic,
      reverseCurve: Curves.easeInCubic,
    );

    // Incoming page glides softly from right + subtle scale up + crisp fade
    final Animation<Offset> enterSlide = Tween<Offset>(
      begin: const Offset(0.09, 0.0),
      end: Offset.zero,
    ).animate(enterCurve);
    final Animation<double> enterScale = Tween<double>(
      begin: 0.965,
      end: 1.0,
    ).animate(enterCurve);
    final Animation<double> enterFade = Tween<double>(
      begin: 0.0,
      end: 1.0,
    ).animate(
      CurvedAnimation(
        parent: animation,
        curve: const Interval(0.0, 0.65, curve: Curves.easeOut),
      ),
    );

    // Outgoing page underneath gently recedes with parallax depth
    final Animation<Offset> exitSlide = Tween<Offset>(
      begin: Offset.zero,
      end: const Offset(-0.06, 0.0),
    ).animate(exitCurve);
    final Animation<double> exitScale = Tween<double>(
      begin: 1.0,
      end: 0.955,
    ).animate(exitCurve);

    return SlideTransition(
      position: exitSlide,
      child: ScaleTransition(
        scale: exitScale,
        child: FadeTransition(
          opacity: enterFade,
          child: SlideTransition(
            position: enterSlide,
            child: ScaleTransition(
              scale: enterScale,
              child: child,
            ),
          ),
        ),
      ),
    );
  }
}

/// Custom smooth route with come-in & come-out slide, scale, and fade motion.
PageRoute<T> smoothPageRoute<T>(
  Widget page, {
  bool fromBottom = false,
  Duration duration = const Duration(milliseconds: 340),
}) {
  return PageRouteBuilder<T>(
    transitionDuration: duration,
    reverseTransitionDuration: const Duration(milliseconds: 260),
    pageBuilder: (_, _, _) => page,
    transitionsBuilder: (context, animation, secondaryAnimation, child) {
      if (MediaQuery.disableAnimationsOf(context)) return child;
      final CurvedAnimation enter = CurvedAnimation(
        parent: animation,
        curve: Curves.easeOutCubic,
        reverseCurve: Curves.easeInCubic,
      );
      final CurvedAnimation exit = CurvedAnimation(
        parent: secondaryAnimation,
        curve: Curves.easeOutCubic,
      );
      final Offset startOffset =
          fromBottom ? const Offset(0.0, 0.08) : const Offset(0.08, 0.0);
      return SlideTransition(
        position: Tween<Offset>(
          begin: Offset.zero,
          end: fromBottom ? const Offset(0.0, -0.03) : const Offset(-0.06, 0.0),
        ).animate(exit),
        child: ScaleTransition(
          scale: Tween<double>(begin: 1.0, end: 0.96).animate(exit),
          child: FadeTransition(
            opacity: CurvedAnimation(
              parent: animation,
              curve: const Interval(0.0, 0.72, curve: Curves.easeOut),
            ),
            child: SlideTransition(
              position: Tween<Offset>(
                begin: startOffset,
                end: Offset.zero,
              ).animate(enter),
              child: ScaleTransition(
                scale: Tween<double>(begin: 0.965, end: 1.0).animate(enter),
                child: child,
              ),
            ),
          ),
        ),
      );
    },
  );
}

/// Staggered entrance animation (fade + gentle slide + subtle scale) for cards,
/// headings, and sections as a screen appears.
class MotionReveal extends StatefulWidget {
  const MotionReveal({
    super.key,
    required this.child,
    this.delayMs = 0,
    this.duration = const Duration(milliseconds: 380),
    this.offset = const Offset(0, 18),
    this.beginScale = 0.97,
  });

  final Widget child;
  final int delayMs;
  final Duration duration;
  final Offset offset;
  final double beginScale;

  @override
  State<MotionReveal> createState() => _MotionRevealState();
}

class _MotionRevealState extends State<MotionReveal>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;
  late final Animation<double> _curved;
  Timer? _delayTimer;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: widget.duration,
    );
    _curved = CurvedAnimation(
      parent: _controller,
      curve: Curves.easeOutCubic,
    );
    if (widget.delayMs <= 0) {
      _controller.forward();
    } else {
      _delayTimer = Timer(Duration(milliseconds: widget.delayMs), () {
        if (mounted) _controller.forward();
      });
    }
  }

  @override
  void dispose() {
    _delayTimer?.cancel();
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) {
      return widget.child;
    }
    return AnimatedBuilder(
      animation: _curved,
      child: widget.child,
      builder: (context, child) {
        final double t = _curved.value;
        final double inv = 1.0 - t;
        final double scale = widget.beginScale + (1.0 - widget.beginScale) * t;
        return Opacity(
          opacity: t.clamp(0.0, 1.0),
          child: Transform.translate(
            offset: Offset(widget.offset.dx * inv, widget.offset.dy * inv),
            child: Transform.scale(
              scale: scale,
              child: child,
            ),
          ),
        );
      },
    );
  }
}

/// Directional come-in / come-out switcher:
/// - [forward] == true: incoming glides in from right, outgoing glides out left.
/// - [forward] == false: incoming glides in from left, outgoing glides out right.
class DirectionalSlideSwitcher extends StatelessWidget {
  const DirectionalSlideSwitcher({
    super.key,
    required this.child,
    this.forward = true,
    this.duration = const Duration(milliseconds: 300),
  });

  final Widget child;
  final bool forward;
  final Duration duration;

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) {
      return child;
    }
    final double dir = forward ? 1.0 : -1.0;
    return AnimatedSwitcher(
      duration: duration,
      reverseDuration: const Duration(milliseconds: 240),
      switchInCurve: Curves.easeOutCubic,
      switchOutCurve: Curves.easeInCubic,
      layoutBuilder: (Widget? currentChild, List<Widget> previousChildren) {
        return Stack(
          alignment: Alignment.topCenter,
          children: [
            ...previousChildren,
            ?currentChild,
          ],
        );
      },
      transitionBuilder: (Widget childWidget, Animation<double> anim) {
        final bool isIncoming = childWidget.key == child.key;
        final Offset begin = isIncoming
            ? Offset(0.10 * dir, 0.0)
            : Offset(-0.08 * dir, 0.0);
        return FadeTransition(
          opacity: anim,
          child: SlideTransition(
            position: Tween<Offset>(
              begin: begin,
              end: Offset.zero,
            ).animate(anim),
            child: ScaleTransition(
              scale: Tween<double>(begin: 0.975, end: 1.0).animate(anim),
              child: childWidget,
            ),
          ),
        );
      },
      child: child,
    );
  }
}

/// Animated tab stack for [AppShell]: keeps all tab states alive while smoothly
/// sliding/scaling/fading between tabs and setting settled inactive tabs
/// [Offstage] so hit testing and accessibility stay spotless.
class AnimatedTabStack extends StatefulWidget {
  const AnimatedTabStack({
    super.key,
    required this.index,
    required this.children,
    this.duration = const Duration(milliseconds: 280),
  });

  final int index;
  final List<Widget> children;
  final Duration duration;

  @override
  State<AnimatedTabStack> createState() => _AnimatedTabStackState();
}

class _AnimatedTabStackState extends State<AnimatedTabStack>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;
  late final Animation<double> _curved;
  int _currentIndex = 0;
  int? _exitingIndex;
  int _direction = 1;

  @override
  void initState() {
    super.initState();
    _currentIndex = widget.index;
    _controller = AnimationController(
      vsync: this,
      duration: widget.duration,
      value: 1.0,
    );
    _curved = CurvedAnimation(
      parent: _controller,
      curve: Curves.easeOutCubic,
    );
    _controller.addStatusListener((AnimationStatus status) {
      if (status == AnimationStatus.completed && _exitingIndex != null) {
        if (mounted) {
          setState(() => _exitingIndex = null);
        }
      }
    });
  }

  @override
  void didUpdateWidget(covariant AnimatedTabStack oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.index != _currentIndex) {
      _exitingIndex = _currentIndex;
      _direction = widget.index > _currentIndex ? 1 : -1;
      _currentIndex = widget.index;
      _controller.forward(from: 0.0);
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final bool reduceMotion = MediaQuery.disableAnimationsOf(context);
    return AnimatedBuilder(
      animation: _curved,
      builder: (context, _) {
        final double t = reduceMotion ? 1.0 : _curved.value;
        return Stack(
          fit: StackFit.expand,
          children: [
            for (int i = 0; i < widget.children.length; i++)
              _buildTabLayer(i, t, reduceMotion),
          ],
        );
      },
    );
  }

  Widget _buildTabLayer(int i, double t, bool reduceMotion) {
    final bool isCurrent = i == _currentIndex;
    final bool isExiting = !reduceMotion && i == _exitingIndex && t < 1.0;
    final bool visible = isCurrent || isExiting;

    double opacity = 1.0;
    double dx = 0.0;
    double scale = 1.0;

    if (!reduceMotion) {
      if (isCurrent && _exitingIndex != null) {
        opacity = t.clamp(0.0, 1.0);
        dx = (1.0 - t) * 26.0 * _direction;
        scale = 0.97 + 0.03 * t;
      } else if (isExiting) {
        opacity = (1.0 - t).clamp(0.0, 1.0);
        dx = -t * 22.0 * _direction;
        scale = 1.0 - 0.03 * t;
      }
    }

    return Offstage(
      offstage: !visible,
      child: TickerMode(
        enabled: visible,
        child: IgnorePointer(
          ignoring: !isCurrent,
          child: Opacity(
            opacity: opacity,
            child: Transform.translate(
              offset: Offset(dx, 0),
              child: Transform.scale(
                scale: scale,
                child: widget.children[i],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
