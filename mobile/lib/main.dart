import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';

import 'data/library_store.dart';
import 'screens/app_shell.dart';
import 'screens/welcome_screen.dart';
import 'widgets/app_motion.dart';
import 'widgets/skeleton_loading.dart';
import 'widgets/ui_kit.dart';
import 'widgets/browser_insets_stub.dart'
    if (dart.library.js_interop) 'widgets/browser_insets.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const SmartBookmarkApp(showWelcomeIfSignedOut: true));
}

class SmartBookmarkApp extends StatefulWidget {
  const SmartBookmarkApp({
    super.key,
    this.store,
    this.initialTabIndex = 0,
    this.showWelcomeIfSignedOut = false,
  });

  final LibraryStore? store;
  final int initialTabIndex;
  final bool showWelcomeIfSignedOut;

  @override
  State<SmartBookmarkApp> createState() => _SmartBookmarkAppState();
}

class _SmartBookmarkAppState extends State<SmartBookmarkApp> {
  late final LibraryStore _store;
  late final bool _ownsStore;

  @override
  void initState() {
    super.initState();
    if (widget.store != null) {
      _store = widget.store!;
      _ownsStore = false;
    } else {
      _store = LibraryStore();
      _ownsStore = true;
    }
    if (!_store.isReady) {
      _store.load();
    }
  }

  @override
  void dispose() {
    if (_ownsStore) {
      _store.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Smart Bookmark',
      debugShowCheckedModeBanner: false,
      builder: (context, child) {
        if (!kIsWeb || child == null) return child ?? const SizedBox.shrink();
        return LayoutBuilder(
          builder: (context, constraints) {
            if (constraints.maxWidth <= 520 || constraints.maxHeight <= 520) {
              return ValueListenableBuilder<EdgeInsets>(
                valueListenable: browserInsets,
                child: child,
                builder: (context, insets, content) {
                  final mq = MediaQuery.of(context);
                  return MediaQuery(
                    data: mq.copyWith(
                      viewPadding: insets,
                      padding: insets.copyWith(
                        bottom: mq.viewInsets.bottom > 0 ? 0 : insets.bottom,
                      ),
                    ),
                    child: content!,
                  );
                },
              );
            }
            const double targetWidth = 412;
            final double maxAvailableHeight = constraints.maxHeight - 36;
            final double targetHeight = maxAvailableHeight < 480
                ? constraints.maxHeight
                : maxAvailableHeight.clamp(480.0, 892.0);
            final MediaQueryData mq = MediaQuery.of(context);
            return ColoredBox(
              color: const Color(0xFF0E131B),
              child: Center(
                child: Container(
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(36),
                    border: Border.all(
                      color: const Color(0xFF283244),
                      width: 6,
                    ),
                    boxShadow: const [
                      BoxShadow(
                        color: Color(0x66000000),
                        blurRadius: 48,
                        offset: Offset(0, 20),
                      ),
                    ],
                  ),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(30),
                    child: SizedBox(
                      width: targetWidth,
                      height: targetHeight,
                      child: MediaQuery(
                        data: mq.copyWith(
                          size: Size(targetWidth, targetHeight),
                          padding: EdgeInsets.zero,
                          viewPadding: EdgeInsets.zero,
                        ),
                        child: child,
                      ),
                    ),
                  ),
                ),
              ),
            );
          },
        );
      },
      theme: ThemeData(
        useMaterial3: true,
        fontFamily: 'Roboto',
        scaffoldBackgroundColor: kWarmBackground,
        colorScheme: ColorScheme.fromSeed(
          seedColor: kNearBlack,
          surface: kWarmBackground,
        ),
        textSelectionTheme: const TextSelectionThemeData(
          cursorColor: kNearBlack,
          selectionColor: Color(0x33111111),
        ),
        pageTransitionsTheme: const PageTransitionsTheme(
          builders: {
            TargetPlatform.android: AppPageTransitionsBuilder(),
            TargetPlatform.iOS: AppPageTransitionsBuilder(),
            TargetPlatform.windows: AppPageTransitionsBuilder(),
            TargetPlatform.macOS: AppPageTransitionsBuilder(),
            TargetPlatform.linux: AppPageTransitionsBuilder(),
          },
        ),
      ),
      home: AnimatedBuilder(
        animation: _store,
        builder: (context, _) {
          final Widget screen;
          if (!_store.isReady) {
            screen = const Scaffold(
              key: ValueKey<String>('root_loading'),
              backgroundColor: kWarmBackground,
              body: AppMeshBackground(child: LibraryStartupSkeleton()),
            );
          } else if (widget.showWelcomeIfSignedOut &&
              _store.preferences.accountUsername == null &&
              !_store.preferences.authWelcomeDismissed) {
            screen = WelcomeScreen(
              key: const ValueKey<String>('root_welcome'),
              store: _store,
            );
          } else {
            screen = AppShell(
              key: const ValueKey<String>('root_shell'),
              store: _store,
              initialTabIndex: widget.initialTabIndex,
            );
          }

          return AnimatedSwitcher(
            duration: const Duration(milliseconds: 320),
            switchInCurve: Curves.easeOutCubic,
            switchOutCurve: Curves.easeInCubic,
            transitionBuilder: (child, anim) => FadeTransition(
              opacity: anim,
              child: ScaleTransition(
                scale: Tween<double>(begin: 0.98, end: 1.0).animate(anim),
                child: child,
              ),
            ),
            child: screen,
          );
        },
      ),
    );
  }
}
