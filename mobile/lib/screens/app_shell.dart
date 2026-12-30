import 'dart:math' as math;
import 'dart:ui';

import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../widgets/app_motion.dart';
import '../widgets/ui_kit.dart';
import 'library_tab.dart';
import 'read_later_tab.dart';
import 'settings_tab.dart';
import 'tools_tab.dart';

class AppShell extends StatefulWidget {
  const AppShell({
    super.key,
    required this.store,
    this.initialTabIndex = 0, // Open 3D Library first
  });

  final LibraryStore store;
  final int initialTabIndex;

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  static const List<({String label, IconData icon, IconData activeIcon})>
      _tabs = [
    (
      label: 'Library',
      icon: Icons.folder_outlined,
      activeIcon: Icons.folder,
    ),
    (
      label: 'Read later',
      icon: Icons.schedule_outlined,
      activeIcon: Icons.schedule,
    ),
    (
      label: 'Add',
      icon: Icons.add_box_outlined,
      activeIcon: Icons.add_box_outlined,
    ),
    (
      label: 'Settings',
      icon: Icons.settings_outlined,
      activeIcon: Icons.settings,
    ),
  ];

  static const Duration _animDuration = Duration(milliseconds: 320);
  static const Curve _animCurve = Curves.easeOutCubic;

  late int _currentIndex;

  @override
  void initState() {
    super.initState();
    _currentIndex = widget.initialTabIndex;
  }

  void _selectTab(int index) {
    FocusScope.of(context).unfocus();
    if (_currentIndex != index) {
      setState(() => _currentIndex = index);
    }
  }

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      behavior: HitTestBehavior.translucent,
      onTap: () => FocusScope.of(context).unfocus(),
      child: Scaffold(
        backgroundColor: kWarmBackground,
        body: AppMeshBackground(
          child: Stack(
            children: [
              // Full-height content layer behind the floating curved menu
              Positioned.fill(
                child: SafeArea(
                  bottom: false,
                  child: AnimatedTabStack(
                    index: _currentIndex,
                    children: [
                      LibraryTab(store: widget.store),
                      ReadLaterTab(store: widget.store),
                      ToolsTab(store: widget.store),
                      SettingsTab(store: widget.store),
                    ],
                  ),
                ),
              ),

              // Front-layer floating curved capsule menu with sliding dark pill
              Positioned(
                left: 0,
                right: 0,
                bottom: 0,
                child: SafeArea(
                  top: false,
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(18, 0, 18, 14),
                    child: Container(
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(32),
                        boxShadow: const [
                          BoxShadow(
                            color: Color(0x22000000),
                            blurRadius: 18,
                            offset: Offset(0, 6),
                          ),
                        ],
                      ),
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(32),
                        child: BackdropFilter(
                          filter: ImageFilter.blur(sigmaX: 14, sigmaY: 14),
                          child: Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 7,
                              vertical: 7,
                            ),
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.72),
                              borderRadius: BorderRadius.circular(32),
                              border: Border.all(
                                color: Colors.white.withValues(alpha: 0.82),
                                width: 1.2,
                              ),
                            ),
                            child: LayoutBuilder(
                              builder: (context, constraints) {
                                final double totalWidth = constraints.maxWidth;
                                final double activeWidth = math.min(
                                  totalWidth * 0.44,
                                  math.max(122.0, totalWidth * 0.39),
                                );
                                final double inactiveWidth =
                                    (totalWidth - activeWidth) /
                                        (_tabs.length - 1);
                                const double pillHeight = 46.0;

                                double itemLeft(int index) {
                                  if (index <= _currentIndex) {
                                    return index * inactiveWidth;
                                  }
                                  return activeWidth +
                                      (index - 1) * inactiveWidth;
                                }

                                double itemWidth(int index) =>
                                    index == _currentIndex
                                        ? activeWidth
                                        : inactiveWidth;

                                return SizedBox(
                                  height: pillHeight,
                                  child: Stack(
                                    children: [
                                      // Smoothly sliding dark active pill
                                      AnimatedPositioned(
                                        duration: _animDuration,
                                        curve: _animCurve,
                                        left: _currentIndex * inactiveWidth,
                                        top: 0,
                                        width: activeWidth,
                                        height: pillHeight,
                                        child: DecoratedBox(
                                          decoration: BoxDecoration(
                                            color: kNearBlack,
                                            borderRadius:
                                                BorderRadius.circular(25),
                                            boxShadow: const [
                                              BoxShadow(
                                                color: Color(0x28000000),
                                                blurRadius: 8,
                                                offset: Offset(0, 2),
                                              ),
                                            ],
                                          ),
                                        ),
                                      ),

                                      // Tab slots that slide cleanly as the pill moves
                                      for (int i = 0; i < _tabs.length; i++)
                                        AnimatedPositioned(
                                          duration: _animDuration,
                                          curve: _animCurve,
                                          left: itemLeft(i),
                                          top: 0,
                                          width: itemWidth(i),
                                          height: pillHeight,
                                          child: _SlidingNavItem(
                                            label: _tabs[i].label,
                                            icon: _tabs[i].icon,
                                            activeIcon: _tabs[i].activeIcon,
                                            selected: _currentIndex == i,
                                            onTap: () => _selectTab(i),
                                          ),
                                        ),
                                    ],
                                  ),
                                );
                              },
                            ),
                          ),
                        ),
                      ),
                    ),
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

class _SlidingNavItem extends StatelessWidget {
  const _SlidingNavItem({
    required this.label,
    required this.icon,
    required this.activeIcon,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final IconData icon;
  final IconData activeIcon;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      selected: selected,
      label: label,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: onTap,
        child: Center(
          child: TweenAnimationBuilder<Color?>(
            duration: const Duration(milliseconds: 240),
            curve: Curves.easeOut,
            tween: ColorTween(
              end: selected ? Colors.white : const Color(0xFF2B2B2B),
            ),
            builder: (context, iconColor, _) {
              return Row(
                mainAxisSize: MainAxisSize.min,
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  AnimatedScale(
                    duration: const Duration(milliseconds: 240),
                    curve: Curves.easeOutBack,
                    scale: selected ? 1.0 : 0.96,
                    child: Icon(
                      selected ? activeIcon : icon,
                      size: 21,
                      color: iconColor,
                    ),
                  ),
                  ClipRect(
                    child: AnimatedSize(
                      duration: const Duration(milliseconds: 260),
                      curve: Curves.easeOutCubic,
                      child: selected
                          ? Padding(
                              padding: const EdgeInsets.only(left: 7),
                              child: AnimatedOpacity(
                                duration: const Duration(milliseconds: 200),
                                opacity: selected ? 1.0 : 0.0,
                                child: Text(
                                  label,
                                  maxLines: 1,
                                  softWrap: false,
                                  overflow: TextOverflow.clip,
                                  style: const TextStyle(
                                    fontSize: 13.5,
                                    fontWeight: FontWeight.w600,
                                    color: Colors.white,
                                  ),
                                ),
                              ),
                            )
                          : const SizedBox.shrink(),
                    ),
                  ),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}
