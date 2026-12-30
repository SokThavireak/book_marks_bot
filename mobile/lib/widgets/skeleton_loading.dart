import 'package:flutter/material.dart';

/// Smooth animated shimmer skeleton box that respects reduced-motion settings.
class ShimmerBox extends StatefulWidget {
  const ShimmerBox({
    super.key,
    this.width,
    this.height,
    this.borderRadius = const BorderRadius.all(Radius.circular(10)),
    this.dark = false,
  });

  final double? width;
  final double? height;
  final BorderRadius borderRadius;
  final bool dark;

  @override
  State<ShimmerBox> createState() => _ShimmerBoxState();
}

class _ShimmerBoxState extends State<ShimmerBox>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1350),
    )..repeat();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final Color base = widget.dark
        ? const Color(0xFF232738)
        : const Color(0xFFEBE4F0);
    final Color highlight = widget.dark
        ? const Color(0xFF343A52)
        : const Color(0xFFFAF7FC);

    if (MediaQuery.disableAnimationsOf(context)) {
      return Container(
        width: widget.width,
        height: widget.height,
        decoration: BoxDecoration(
          color: base,
          borderRadius: widget.borderRadius,
        ),
      );
    }

    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        final double slide = _controller.value * 2.0 - 1.0;
        return Container(
          width: widget.width,
          height: widget.height,
          decoration: BoxDecoration(
            borderRadius: widget.borderRadius,
            gradient: LinearGradient(
              begin: Alignment(slide - 1.0, -0.2),
              end: Alignment(slide + 1.0, 0.2),
              colors: [base, highlight, base],
              stops: const [0.1, 0.5, 0.9],
            ),
          ),
        );
      },
    );
  }
}

/// Full-screen shimmer skeleton displayed while the local library initializes.
class LibraryStartupSkeleton extends StatelessWidget {
  const LibraryStartupSkeleton({super.key});

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 14, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const ShimmerBox(width: 135, height: 20),
            const SizedBox(height: 16),
            const ShimmerBox(width: 195, height: 34),
            const SizedBox(height: 18),
            const ShimmerBox(
              width: double.infinity,
              height: 44,
              borderRadius: BorderRadius.all(Radius.circular(22)),
            ),
            const SizedBox(height: 18),
            const Row(
              children: [
                ShimmerBox(width: 34, height: 18),
                SizedBox(width: 22),
                ShimmerBox(width: 56, height: 18),
                SizedBox(width: 22),
                ShimmerBox(width: 56, height: 18),
              ],
            ),
            const SizedBox(height: 20),
            for (int i = 0; i < 4; i++) ...[
              const ShimmerBox(
                width: double.infinity,
                height: 78,
                borderRadius: BorderRadius.all(Radius.circular(22)),
              ),
              const SizedBox(height: 10),
            ],
          ],
        ),
      ),
    );
  }
}

/// Shimmer skeleton for a website / OpenGraph preview card while metadata loads.
class WebsiteCardSkeleton extends StatelessWidget {
  const WebsiteCardSkeleton({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      color: Colors.white,
      child: const Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              ShimmerBox(
                width: 44,
                height: 44,
                borderRadius: BorderRadius.all(Radius.circular(12)),
              ),
              SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    ShimmerBox(width: double.infinity, height: 14),
                    SizedBox(height: 8),
                    ShimmerBox(width: 170, height: 11),
                  ],
                ),
              ),
            ],
          ),
          SizedBox(height: 12),
          ShimmerBox(width: double.infinity, height: 10),
          SizedBox(height: 6),
          ShimmerBox(width: 220, height: 10),
        ],
      ),
    );
  }
}

/// Full webpage skeleton shown over an active WebView while the live page loads.
class LiveWebPageSkeleton extends StatelessWidget {
  const LiveWebPageSkeleton({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      color: Colors.white,
      padding: const EdgeInsets.all(16),
      child: const Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ShimmerBox(
            width: double.infinity,
            height: 110,
            borderRadius: BorderRadius.all(Radius.circular(14)),
          ),
          SizedBox(height: 14),
          ShimmerBox(width: 210, height: 16),
          SizedBox(height: 10),
          ShimmerBox(width: double.infinity, height: 11),
          SizedBox(height: 7),
          ShimmerBox(width: double.infinity, height: 11),
          SizedBox(height: 7),
          ShimmerBox(width: 165, height: 11),
        ],
      ),
    );
  }
}

/// Dark video player skeleton shown while a 15s video preview initializes.
class VideoPreviewSkeleton extends StatelessWidget {
  const VideoPreviewSkeleton({super.key});

  @override
  Widget build(BuildContext context) {
    return const Stack(
      fit: StackFit.expand,
      children: [
        ShimmerBox(
          width: double.infinity,
          height: double.infinity,
          borderRadius: BorderRadius.zero,
          dark: true,
        ),
        Center(
          child: ShimmerBox(
            width: 124,
            height: 40,
            borderRadius: BorderRadius.all(Radius.circular(999)),
            dark: true,
          ),
        ),
      ],
    );
  }
}

/// Square shimmer skeleton matching [BookmarkMediaCard] while loading more cards.
class BookmarkCardSkeleton extends StatelessWidget {
  const BookmarkCardSkeleton({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: Colors.black.withValues(alpha: 0.06),
          width: 1,
        ),
        boxShadow: const [
          BoxShadow(
            color: Color(0x10000000),
            blurRadius: 10,
            offset: Offset(0, 3),
          ),
        ],
      ),
      clipBehavior: Clip.antiAlias,
      child: const Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Expanded(
            flex: 11,
            child: ShimmerBox(
              width: double.infinity,
              height: double.infinity,
              borderRadius: BorderRadius.zero,
            ),
          ),
          Expanded(
            flex: 8,
            child: Padding(
              padding: EdgeInsets.fromLTRB(10, 10, 10, 10),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      ShimmerBox(width: double.infinity, height: 11),
                      SizedBox(height: 6),
                      ShimmerBox(width: 92, height: 11),
                    ],
                  ),
                  ShimmerBox(width: 76, height: 9),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
