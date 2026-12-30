import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../data/library_store.dart';
import '../services/external_services.dart';
import '../widgets/app_motion.dart';
import '../widgets/ui_kit.dart';
import 'onboarding_premium_screens.dart';

enum AuthEmailMode { signIn, signUp }

/// Welcome / Login landing screen styled with a full-bleed architectural
/// pastel-folder hero, deep slate lower gradient, top-right "Skip" pill,
/// primary white "Continue with Google" pill, and frosted "Sign in with Email"
/// pill.
class AuthWelcomeScreen extends StatelessWidget {
  const AuthWelcomeScreen({
    super.key,
    required this.store,
    this.isModalRoute = false,
  });

  final LibraryStore store;
  final bool isModalRoute;

  void _completeSkip(BuildContext context) {
    store.setAuthWelcomeDismissed(true);
    final bool isNewUser = !store.preferences.hasCompletedOnboarding;
    Navigator.of(context).pushAndRemoveUntil(
      smoothPageRoute<void>(
        isNewUser
            ? NewUserOnboardingScreen(store: store)
            : PremiumOfferScreen(store: store),
        fromBottom: true,
        duration: const Duration(milliseconds: 280),
      ),
      (Route<dynamic> route) => route.isFirst,
    );
  }

  Future<void> _continueWithGoogle(BuildContext context) async {
    final String url = store.preferences.backendUrl.trim();
    final bool opened = await store.linkService.openUrl(url);
    if (!context.mounted) return;
    if (opened) {
      showAppSnackBar(
        context,
        'Finish Google sign-in in your browser, or sign in with email here.',
      );
    } else {
      showAppSnackBar(
        context,
        'Could not open browser for Google sign-in.',
      );
    }
  }

  void _openEmailFlow(BuildContext context, AuthEmailMode mode) {
    Navigator.of(context).push(
      smoothPageRoute<void>(
        AuthEmailFlowScreen(
          store: store,
          initialMode: mode,
          popParentOnSuccess: isModalRoute,
        ),
        fromBottom: true,
      ),
    );
  }

  void _showLegalDialog(BuildContext context, String title, String body) {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        title: Text(
          title,
          style: const TextStyle(fontWeight: FontWeight.w700, color: kNearBlack),
        ),
        content: Text(
          body,
          style: const TextStyle(fontSize: 14, height: 1.45, color: kMutedInk),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text(
              'Close',
              style: TextStyle(color: kNearBlack, fontWeight: FontWeight.w600),
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF425A68),
      body: Stack(
        fit: StackFit.expand,
        children: [
          // Full-bleed atmospheric sky + 3D layered folder architectural hero
          const _WelcomeHeroBackdrop(),

          // Smooth vertical gradient blending into deep slate-teal lower half
          const DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [
                  Color(0x003D5564),
                  Color(0x18435C6B),
                  Color(0xCC4B6675),
                  Color(0xFA455F6E),
                  Color(0xFF3A515F),
                ],
                stops: [0.0, 0.36, 0.56, 0.72, 1.0],
              ),
            ),
          ),

          // Foreground interactive content
          SafeArea(
            child: LayoutBuilder(
              builder: (context, bounds) => SingleChildScrollView(
                child: SizedBox(
                  height: bounds.maxHeight.clamp(540.0, double.infinity),
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(24, 10, 24, 20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        // Top-right frosted "Skip" pill
                        Align(
                          alignment: Alignment.centerRight,
                          child: Material(
                            color: Colors.white.withValues(alpha: 0.72),
                            shape: const StadiumBorder(),
                            child: InkWell(
                              onTap: () => _completeSkip(context),
                              customBorder: const StadiumBorder(),
                              child: Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 18,
                                  vertical: 8,
                                ),
                                decoration: ShapeDecoration(
                                  shape: StadiumBorder(
                                    side: BorderSide(
                                      color: Colors.white.withValues(
                                        alpha: 0.85,
                                      ),
                                      width: 1,
                                    ),
                                  ),
                                ),
                                child: const Text(
                                  'Skip',
                                  style: TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.w600,
                                    color: Color(0xFF2B3842),
                                  ),
                                ),
                              ),
                            ),
                          ),
                        ),

                        const Expanded(child: _LoginFolders()),

                        // Centered bold white headline & subtitle
                        const MotionReveal(
                          delayMs: 110,
                          offset: Offset(0, 20),
                          child: Text(
                            'Smart Bookmark\nLibrary',
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              fontSize: 33,
                              fontWeight: FontWeight.w700,
                              height: 1.12,
                              letterSpacing: -0.6,
                              color: Colors.white,
                            ),
                          ),
                        ),
                        const SizedBox(height: 12),
                        MotionReveal(
                          delayMs: 170,
                          offset: const Offset(0, 16),
                          child: Text(
                            'Log in to sync your saved links, reminders,\nand keep your library running smoothly.',
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              fontSize: 14.5,
                              height: 1.4,
                              color: Colors.white.withValues(alpha: 0.88),
                            ),
                          ),
                        ),
                        const SizedBox(height: 28),

                        // Primary full-width white pill button: Continue with Google
                        MotionReveal(
                          delayMs: 220,
                          offset: const Offset(0, 20),
                          child: SizedBox(
                            height: 54,
                            child: ElevatedButton(
                              onPressed: () => _continueWithGoogle(context),
                              style: ElevatedButton.styleFrom(
                                backgroundColor: Colors.white,
                                foregroundColor: kNearBlack,
                                elevation: 0,
                                shape: const StadiumBorder(),
                              ),
                              child: const Row(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  _GoogleLogoMark(size: 20),
                                  SizedBox(width: 10),
                                  Text(
                                    'Continue with Google',
                                    style: TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w700,
                                      color: kNearBlack,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(height: 12),

                        // Secondary translucent outlined pill: Sign in with Email
                        MotionReveal(
                          delayMs: 270,
                          offset: const Offset(0, 18),
                          child: SizedBox(
                            height: 54,
                            child: OutlinedButton(
                              onPressed: () =>
                                  _openEmailFlow(context, AuthEmailMode.signIn),
                              style: OutlinedButton.styleFrom(
                                backgroundColor: Colors.white.withValues(
                                  alpha: 0.14,
                                ),
                                foregroundColor: Colors.white,
                                side: BorderSide(
                                  color: Colors.white.withValues(alpha: 0.36),
                                  width: 1.2,
                                ),
                                shape: const StadiumBorder(),
                              ),
                              child: const Text(
                                'Sign in with Email',
                                style: TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.w600,
                                  color: Colors.white,
                                ),
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(height: 18),

                        // Legal footer matching reference
                        Wrap(
                          alignment: WrapAlignment.center,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            Text(
                              'I have read and agree to the ',
                              style: TextStyle(
                                fontSize: 12.5,
                                color: Colors.white.withValues(alpha: 0.8),
                              ),
                            ),
                            GestureDetector(
                              onTap: () => _showLegalDialog(
                                context,
                                'Terms of Service',
                                'Smart Bookmark stores your links privately on your device and syncs only when you sign in to your account.',
                              ),
                              child: const Text(
                                'Terms of Service',
                                style: TextStyle(
                                  fontSize: 12.5,
                                  fontWeight: FontWeight.w600,
                                  color: Colors.white,
                                  decoration: TextDecoration.underline,
                                  decorationColor: Colors.white,
                                ),
                              ),
                            ),
                            Text(
                              ' and ',
                              style: TextStyle(
                                fontSize: 12.5,
                                color: Colors.white.withValues(alpha: 0.8),
                              ),
                            ),
                            GestureDetector(
                              onTap: () => _showLegalDialog(
                                context,
                                'Privacy Policy',
                                'Your bookmarks, reminders, and folder organization stay private. Telegram bot tokens remain strictly on the server.',
                              ),
                              child: const Text(
                                'Privacy Policy',
                                style: TextStyle(
                                  fontSize: 12.5,
                                  fontWeight: FontWeight.w600,
                                  color: Colors.white,
                                  decoration: TextDecoration.underline,
                                  decorationColor: Colors.white,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    ).browserTheme(const Color(0xFFE7EFF4));
  }
}

/// Atmospheric architectural hero illustration with floating 3D pastel folders.
class _WelcomeHeroBackdrop extends StatelessWidget {
  const _WelcomeHeroBackdrop();

  @override
  Widget build(BuildContext context) {
    return Stack(
      fit: StackFit.expand,
      children: [
        // Bright overcast sky transitioning to calm mist
        const DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [
                Color(0xFFE7EFF4),
                Color(0xFFD6E2EA),
                Color(0xFF9FB4C2),
                Color(0xFF476271),
              ],
              stops: [0.0, 0.34, 0.62, 1.0],
            ),
          ),
        ),
        // Subtle architectural light bands & glass perspective grid
        CustomPaint(painter: _ArchitecturalBackdropPainter()),
      ],
    );
  }
}

// Scale the artwork to the remaining space after the controls are laid out.
class _LoginFolders extends StatelessWidget {
  const _LoginFolders();

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 18, horizontal: 4),
      child: FittedBox(
        fit: BoxFit.contain,
        child: SizedBox(
          width: 340,
          height: 256,
          child: Transform(
            alignment: Alignment.center,
            transform: Matrix4.identity()
              ..setEntry(3, 2, 0.0014)
              ..rotateX(-0.08)
              ..rotateY(0.05),
            child: const SizedBox(
              height: 256,
              child: Stack(
                clipBehavior: Clip.none,
                children: [
                  Positioned(
                    top: 0,
                    left: 16,
                    right: 16,
                    height: 112,
                    child: MotionReveal(
                      delayMs: 40,
                      offset: Offset(0, 26),
                      child: _HeroMiniFolder(
                        color: Color(0xFF95EAF0),
                        title: 'Research',
                        meta: '12 links · 3 folders',
                      ),
                    ),
                  ),
                  Positioned(
                    top: 66,
                    left: 8,
                    right: 8,
                    height: 112,
                    child: MotionReveal(
                      delayMs: 110,
                      offset: Offset(0, 28),
                      child: _HeroMiniFolder(
                        color: Color(0xFFD8C0F6),
                        title: 'Reading',
                        meta: '8 links · 2 folders',
                      ),
                    ),
                  ),
                  Positioned(
                    top: 132,
                    left: 0,
                    right: 0,
                    height: 118,
                    child: MotionReveal(
                      delayMs: 180,
                      offset: Offset(0, 30),
                      child: _HeroMiniFolder(
                        color: Color(0xFFDFF7A2),
                        title: 'Recipes',
                        meta: '24 links · 4 folders',
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _HeroMiniFolder extends StatelessWidget {
  const _HeroMiniFolder({
    required this.color,
    required this.title,
    required this.meta,
  });

  final Color color;
  final String title;
  final String meta;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(18, 16, 18, 14),
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(22),
        border: Border.all(
          color: Colors.white.withValues(alpha: 0.72),
          width: 1.2,
        ),
        boxShadow: const [
          BoxShadow(
            color: Color(0x260E1F2A),
            blurRadius: 18,
            offset: Offset(0, 8),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            meta,
            style: TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w500,
              color: kNearBlack.withValues(alpha: 0.65),
            ),
          ),
          const SizedBox(height: 2),
          Text(
            title,
            style: const TextStyle(
              fontSize: 18,
              fontWeight: FontWeight.w700,
              color: kNearBlack,
            ),
          ),
        ],
      ),
    );
  }
}

class _ArchitecturalBackdropPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final Paint glow = Paint()
      ..shader = const RadialGradient(
        center: Alignment(0.0, -0.5),
        radius: 0.85,
        colors: [
          Color(0x99FFFFFF),
          Color(0x00FFFFFF),
        ],
      ).createShader(Rect.fromLTWH(0, 0, size.width, size.height));
    canvas.drawRect(Rect.fromLTWH(0, 0, size.width, size.height), glow);

    final Paint linePaint = Paint()
      ..color = Colors.white.withValues(alpha: 0.22)
      ..strokeWidth = 1.0;

    // Subtle geometric architectural lines across the upper glass facade
    for (int i = 1; i <= 5; i++) {
      final double y = size.height * (0.08 * i);
      canvas.drawLine(Offset(0, y), Offset(size.width, y - 24), linePaint);
    }
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

/// Email Sign-in, Signup, and 6-Digit Verification Code screen styled with a
/// dark atmospheric top brand header and a crisp rounded white bottom sheet.
class AuthEmailFlowScreen extends StatefulWidget {
  const AuthEmailFlowScreen({
    super.key,
    required this.store,
    this.initialMode = AuthEmailMode.signIn,
    this.popParentOnSuccess = false,
  });

  final LibraryStore store;
  final AuthEmailMode initialMode;
  final bool popParentOnSuccess;

  @override
  State<AuthEmailFlowScreen> createState() => _AuthEmailFlowScreenState();
}

enum _EmailFlowStep { credentials, verifyCode }

class _AuthEmailFlowScreenState extends State<AuthEmailFlowScreen> {
  late AuthEmailMode _mode;
  _EmailFlowStep _step = _EmailFlowStep.credentials;

  final TextEditingController _emailCtrl = TextEditingController();
  final TextEditingController _passwordCtrl = TextEditingController();
  bool _obscurePassword = true;
  bool _submitting = false;
  String? _errorText;

  // 6-digit OTP verification state
  final List<TextEditingController> _otpCtrls =
      List<TextEditingController>.generate(6, (_) => TextEditingController());
  final List<FocusNode> _otpNodes =
      List<FocusNode>.generate(6, (_) => FocusNode());
  String? _attemptToken;
  String _maskedEmail = '';
  int _resendSeconds = 0;
  Timer? _resendTimer;

  @override
  void initState() {
    super.initState();
    _mode = widget.initialMode;
  }

  @override
  void dispose() {
    _resendTimer?.cancel();
    _emailCtrl.dispose();
    _passwordCtrl.dispose();
    for (final TextEditingController c in _otpCtrls) {
      c.dispose();
    }
    for (final FocusNode f in _otpNodes) {
      f.dispose();
    }
    super.dispose();
  }

  String get _otpCode => _otpCtrls.map((c) => c.text.trim()).join();

  void _startResendCooldown(int seconds) {
    _resendTimer?.cancel();
    setState(() => _resendSeconds = seconds);
    _resendTimer = Timer.periodic(const Duration(seconds: 1), (Timer t) {
      if (!mounted) {
        t.cancel();
        return;
      }
      if (_resendSeconds <= 1) {
        t.cancel();
        setState(() => _resendSeconds = 0);
      } else {
        setState(() => _resendSeconds -= 1);
      }
    });
  }

  void _finishAuthenticated({required bool isNewUser}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    Navigator.of(context).pushAndRemoveUntil(
      smoothPageRoute<void>(
        isNewUser
            ? NewUserOnboardingScreen(store: widget.store)
            : PremiumOfferScreen(store: widget.store),
        fromBottom: true,
        duration: const Duration(milliseconds: 280),
      ),
      (Route<dynamic> route) => route.isFirst,
    );
  }

  Future<void> _submitCredentials() async {
    final String identifier = _emailCtrl.text.trim();
    final String password = _passwordCtrl.text;
    if (identifier.isEmpty) {
      setState(() => _errorText = 'Enter your email or username.');
      return;
    }
    if (password.isEmpty) {
      setState(() => _errorText = 'Enter your password.');
      return;
    }
    if (_mode == AuthEmailMode.signUp && !identifier.contains('@')) {
      setState(() => _errorText = 'Enter a valid email address.');
      return;
    }
    if (_mode == AuthEmailMode.signUp && password.length < 8) {
      setState(() => _errorText = 'Password must be at least 8 characters.');
      return;
    }

    setState(() {
      _submitting = true;
      _errorText = null;
    });

    if (_mode == AuthEmailMode.signIn) {
      final BackendStatusResult res = await widget.store.signInBackend(
        username: identifier,
        password: password,
      );
      if (!mounted) return;
      setState(() => _submitting = false);
      if (res.authenticated) {
        _finishAuthenticated(isNewUser: false);
      } else {
        setState(() => _errorText = res.message);
      }
      return;
    }

    // Sign up -> request 6-digit verification code from backend
    final EmailSignupChallenge challenge = await widget.store.startEmailSignup(
      email: identifier,
      password: password,
    );
    if (!mounted) return;
    setState(() => _submitting = false);
    if (challenge.ok && challenge.attemptToken != null) {
      for (final TextEditingController c in _otpCtrls) {
        c.clear();
      }
      setState(() {
        _attemptToken = challenge.attemptToken;
        _maskedEmail =
            challenge.maskedEmail ?? HttpBackendService.maskEmail(identifier);
        _step = _EmailFlowStep.verifyCode;
        _errorText = null;
      });
      _startResendCooldown(challenge.resendCooldownSeconds);
      Future<void>.delayed(const Duration(milliseconds: 120), () {
        if (mounted) _otpNodes.first.requestFocus();
      });
    } else {
      setState(() => _errorText = challenge.message);
    }
  }

  Future<void> _verifyOtp() async {
    final String code = _otpCode;
    if (code.length != 6) {
      setState(() => _errorText = 'Enter all 6 digits of your verification code.');
      return;
    }
    final String? token = _attemptToken;
    if (token == null) return;

    setState(() {
      _submitting = true;
      _errorText = null;
    });
    final BackendStatusResult res = await widget.store.verifyEmailSignup(
      attemptToken: token,
      code: code,
    );
    if (!mounted) return;
    setState(() => _submitting = false);
    if (res.authenticated) {
      _finishAuthenticated(isNewUser: true);
    } else {
      setState(() => _errorText = res.message);
    }
  }

  Future<void> _resendCode() async {
    final String? token = _attemptToken;
    if (token == null || _resendSeconds > 0 || _submitting) return;
    setState(() {
      _submitting = true;
      _errorText = null;
    });
    final EmailSignupChallenge res =
        await widget.store.resendEmailSignup(token);
    if (!mounted) return;
    setState(() => _submitting = false);
    if (res.ok) {
      _attemptToken = res.attemptToken ?? token;
      _startResendCooldown(res.resendCooldownSeconds);
      showAppSnackBar(context, res.message);
    } else {
      setState(() => _errorText = res.message);
    }
  }

  void _onOtpDigitChanged(int index, String value) {
    final String digits = value.replaceAll(RegExp(r'[^0-9]'), '');
    if (digits.length > 1) {
      // Full paste support (including leading zeros)
      for (int i = 0; i < 6; i++) {
        _otpCtrls[i].text = i < digits.length ? digits[i] : '';
      }
      final int focusIdx = digits.length >= 6 ? 5 : digits.length;
      _otpNodes[focusIdx].requestFocus();
      setState(() => _errorText = null);
      return;
    }
    if (digits != value) {
      _otpCtrls[index].text = digits;
      _otpCtrls[index].selection =
          TextSelection.collapsed(offset: digits.length);
    }
    if (digits.isNotEmpty && index < 5) {
      _otpNodes[index + 1].requestFocus();
    } else if (digits.isEmpty && index > 0) {
      _otpNodes[index - 1].requestFocus();
    }
    setState(() => _errorText = null);
  }

  Future<void> _openGoogleSignIn() async {
    final bool opened =
        await widget.store.linkService.openUrl(widget.store.preferences.backendUrl);
    if (!mounted) return;
    showAppSnackBar(
      context,
      opened
          ? 'Opened Google sign-in in your browser.'
          : 'Could not open browser for Google sign-in.',
    );
  }

  Future<void> _openTelegramBot() async {
    final bool opened = await widget.store.linkService
        .openUrl('https://t.me/ThavireakBookmarkBot');
    if (!mounted) return;
    showAppSnackBar(
      context,
      opened
          ? 'Send /dashboard in @ThavireakBookmarkBot to get a login link.'
          : 'Could not open Telegram.',
    );
  }

  @override
  Widget build(BuildContext context) {
    final String topBarTitle = _step == _EmailFlowStep.verifyCode
        ? 'Signup'
        : (_mode == AuthEmailMode.signIn ? 'Sign in' : 'Signup');

    return GestureDetector(
      behavior: HitTestBehavior.translucent,
      onTap: () => FocusScope.of(context).unfocus(),
      child: Scaffold(
        backgroundColor: const Color(0xFF0D1224),
        body: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Dark atmospheric brand header (matching Image 2)
            _DarkBrandHeader(),

            // Crisp rounded white bottom sheet taking the remaining height
            Expanded(
              child: Container(
                decoration: const BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.vertical(
                    top: Radius.circular(28),
                  ),
                ),
                clipBehavior: Clip.antiAlias,
                child: SingleChildScrollView(
                  padding: EdgeInsets.fromLTRB(
                    22,
                    18,
                    22,
                    MediaQuery.viewPaddingOf(context).bottom + 24,
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      // Circular back button + centered title
                      Row(
                        children: [
                          Material(
                            color: const Color(0xFFF3F3F6),
                            shape: const CircleBorder(),
                            child: InkWell(
                              customBorder: const CircleBorder(),
                              onTap: () {
                                if (_step == _EmailFlowStep.verifyCode) {
                                  setState(() {
                                    _step = _EmailFlowStep.credentials;
                                    _errorText = null;
                                  });
                                } else {
                                  Navigator.of(context).maybePop();
                                }
                              },
                              child: const SizedBox(
                                width: 38,
                                height: 38,
                                child: Icon(
                                  Icons.chevron_left_rounded,
                                  color: kNearBlack,
                                  size: 22,
                                ),
                              ),
                            ),
                          ),
                          Expanded(
                            child: Text(
                              topBarTitle,
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w600,
                                color: kNearBlack,
                              ),
                            ),
                          ),
                          const SizedBox(width: 38),
                        ],
                      ),
                      const SizedBox(height: 24),

                      DirectionalSlideSwitcher(
                        forward: _step == _EmailFlowStep.verifyCode ||
                            _mode == AuthEmailMode.signUp,
                        child: _step == _EmailFlowStep.credentials
                            ? KeyedSubtree(
                                key: ValueKey<AuthEmailMode>(_mode),
                                child: _buildCredentialsStep(),
                              )
                            : KeyedSubtree(
                                key: const ValueKey<String>('otp_step'),
                                child: _buildVerifyCodeStep(),
                              ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    ).browserTheme(const Color(0xFF0D1224));
  }

  Widget _buildCredentialsStep() {
    final bool isSignUp = _mode == AuthEmailMode.signUp;
    final OutlineInputBorder fieldBorder = OutlineInputBorder(
      borderRadius: BorderRadius.circular(12),
      borderSide: const BorderSide(color: Color(0xFFE1E1E8), width: 1.2),
    );
    final OutlineInputBorder focusedBorder = OutlineInputBorder(
      borderRadius: BorderRadius.circular(12),
      borderSide: const BorderSide(color: kNearBlack, width: 1.5),
    );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          isSignUp ? 'Create your account' : 'Sign in to your account',
          style: const TextStyle(
            fontSize: 25,
            fontWeight: FontWeight.w700,
            letterSpacing: -0.4,
            color: kNearBlack,
          ),
        ),
        const SizedBox(height: 20),
        Text(
          isSignUp ? 'Email address' : 'Email or username',
          style: const TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w600,
            color: kNearBlack,
          ),
        ),
        const SizedBox(height: 6),
        TextField(
          controller: _emailCtrl,
          keyboardType: TextInputType.emailAddress,
          textInputAction: TextInputAction.next,
          decoration: InputDecoration(
            hintText: isSignUp ? 'you@gmail.com' : 'you@gmail.com or username',
            hintStyle: const TextStyle(color: Color(0xFF9A9AA6), fontSize: 15),
            contentPadding:
                const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
            border: fieldBorder,
            enabledBorder: fieldBorder,
            focusedBorder: focusedBorder,
          ),
        ),
        const SizedBox(height: 14),
        const Text(
          'Password',
          style: TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w600,
            color: kNearBlack,
          ),
        ),
        const SizedBox(height: 6),
        TextField(
          controller: _passwordCtrl,
          obscureText: _obscurePassword,
          textInputAction: TextInputAction.done,
          onSubmitted: (_) => _submitCredentials(),
          decoration: InputDecoration(
            hintText: isSignUp ? 'At least 8 characters' : 'Enter your password',
            hintStyle: const TextStyle(color: Color(0xFF9A9AA6), fontSize: 15),
            contentPadding:
                const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
            border: fieldBorder,
            enabledBorder: fieldBorder,
            focusedBorder: focusedBorder,
            suffixIcon: IconButton(
              icon: Icon(
                _obscurePassword
                    ? Icons.visibility_off_outlined
                    : Icons.visibility_outlined,
                size: 20,
                color: kMutedInk,
              ),
              onPressed: () =>
                  setState(() => _obscurePassword = !_obscurePassword),
            ),
          ),
        ),
        if (_errorText != null) ...[
          const SizedBox(height: 10),
          Text(
            _errorText!,
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w500,
              color: Color(0xFFB72E32),
            ),
          ),
        ],
        const SizedBox(height: 20),

        // Solid black pill primary Continue button
        SizedBox(
          height: 54,
          child: ElevatedButton(
            onPressed: _submitting ? null : _submitCredentials,
            style: ElevatedButton.styleFrom(
              backgroundColor: const Color(0xFF0E0E10),
              foregroundColor: Colors.white,
              disabledBackgroundColor: const Color(0xFF66666D),
              elevation: 0,
              shape: const StadiumBorder(),
            ),
            child: _submitting
                ? const SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(
                      strokeWidth: 2.2,
                      color: Colors.white,
                    ),
                  )
                : const Text(
                    'Continue',
                    style: TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w600,
                      color: Colors.white,
                    ),
                  ),
          ),
        ),
        const SizedBox(height: 22),

        // Centered "or" divider
        Row(
          children: [
            Expanded(
              child: Container(height: 1, color: const Color(0xFFECECF1)),
            ),
            const Padding(
              padding: EdgeInsets.symmetric(horizontal: 14),
              child: Text(
                'or',
                style: TextStyle(
                  fontSize: 13.5,
                  fontWeight: FontWeight.w500,
                  color: kMutedInk,
                ),
              ),
            ),
            Expanded(
              child: Container(height: 1, color: const Color(0xFFECECF1)),
            ),
          ],
        ),
        const SizedBox(height: 20),

        // Outlined Google pill button
        SizedBox(
          height: 52,
          child: OutlinedButton(
            onPressed: _openGoogleSignIn,
            style: OutlinedButton.styleFrom(
              backgroundColor: Colors.white,
              foregroundColor: kNearBlack,
              side: const BorderSide(color: Color(0xFFE0E0E6), width: 1.2),
              shape: const StadiumBorder(),
            ),
            child: const Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                _GoogleLogoMark(size: 19),
                SizedBox(width: 10),
                Text(
                  'Continue with Google',
                  style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                    color: kNearBlack,
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),

        // Outlined Telegram pill button
        SizedBox(
          height: 52,
          child: OutlinedButton(
            onPressed: _openTelegramBot,
            style: OutlinedButton.styleFrom(
              backgroundColor: Colors.white,
              foregroundColor: kNearBlack,
              side: const BorderSide(color: Color(0xFFE0E0E6), width: 1.2),
              shape: const StadiumBorder(),
            ),
            child: const Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(Icons.send_rounded, size: 18, color: Color(0xFF229ED9)),
                SizedBox(width: 10),
                Text(
                  'Continue with Telegram',
                  style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                    color: kNearBlack,
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 20),

        // Switch between Sign in and Signup
        Center(
          child: GestureDetector(
            onTap: () {
              setState(() {
                _mode = isSignUp ? AuthEmailMode.signIn : AuthEmailMode.signUp;
                _errorText = null;
              });
            },
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Text.rich(
                TextSpan(
                  style: const TextStyle(
                    fontSize: 14,
                    color: kMutedInk,
                    fontFamily: 'Roboto',
                  ),
                  children: [
                    TextSpan(
                      text: isSignUp
                          ? 'Already have an account? '
                          : "Don't have an account? ",
                    ),
                    TextSpan(
                      text: isSignUp ? 'Sign in' : 'Create account',
                      style: const TextStyle(
                        fontWeight: FontWeight.w700,
                        color: kNearBlack,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildVerifyCodeStep() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          'Enter the 6-digit code sent to\nyou at $_maskedEmail',
          style: const TextStyle(
            fontSize: 23,
            fontWeight: FontWeight.w700,
            height: 1.25,
            letterSpacing: -0.3,
            color: kNearBlack,
          ),
        ),
        const SizedBox(height: 24),

        // 6 separate square digit boxes (matching right side of Image 2)
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            for (int i = 0; i < 6; i++)
              Expanded(
                child: Padding(
                  padding: EdgeInsets.only(right: i < 5 ? 8 : 0),
                  child: SizedBox(
                    height: 54,
                    child: TextField(
                      controller: _otpCtrls[i],
                      focusNode: _otpNodes[i],
                      keyboardType: TextInputType.number,
                      textAlign: TextAlign.center,
                      maxLength: 6,
                      inputFormatters: [
                        FilteringTextInputFormatter.digitsOnly,
                      ],
                      style: const TextStyle(
                        fontSize: 20,
                        fontWeight: FontWeight.w700,
                        color: kNearBlack,
                      ),
                      decoration: InputDecoration(
                        counterText: '',
                        filled: true,
                        fillColor: const Color(0xFFF3F3F6),
                        contentPadding: EdgeInsets.zero,
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(12),
                          borderSide: BorderSide.none,
                        ),
                        focusedBorder: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(12),
                          borderSide:
                              const BorderSide(color: kNearBlack, width: 1.6),
                        ),
                      ),
                      onChanged: (v) => _onOtpDigitChanged(i, v),
                    ),
                  ),
                ),
              ),
          ],
        ),
        if (_errorText != null) ...[
          const SizedBox(height: 12),
          Text(
            _errorText!,
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w500,
              color: Color(0xFFB72E32),
            ),
          ),
        ],
        const SizedBox(height: 24),

        SizedBox(
          height: 54,
          child: ElevatedButton(
            onPressed: _submitting ? null : _verifyOtp,
            style: ElevatedButton.styleFrom(
              backgroundColor: const Color(0xFF0E0E10),
              foregroundColor: Colors.white,
              disabledBackgroundColor: const Color(0xFF66666D),
              elevation: 0,
              shape: const StadiumBorder(),
            ),
            child: _submitting
                ? const SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(
                      strokeWidth: 2.2,
                      color: Colors.white,
                    ),
                  )
                : const Text(
                    'Continue',
                    style: TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w600,
                      color: Colors.white,
                    ),
                  ),
          ),
        ),
        const SizedBox(height: 18),

        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            TextButton(
              onPressed: _resendSeconds > 0 || _submitting ? null : _resendCode,
              child: Text(
                _resendSeconds > 0
                    ? 'Resend code in ${_resendSeconds}s'
                    : 'Resend code',
                style: TextStyle(
                  fontSize: 13.5,
                  fontWeight: FontWeight.w600,
                  color: _resendSeconds > 0 ? kMutedInk : kNearBlack,
                ),
              ),
            ),
            TextButton(
              onPressed: () {
                setState(() {
                  _step = _EmailFlowStep.credentials;
                  _errorText = null;
                });
              },
              child: const Text(
                'Change email',
                style: TextStyle(
                  fontSize: 13.5,
                  fontWeight: FontWeight.w600,
                  color: kNearBlack,
                ),
              ),
            ),
          ],
        ),
      ],
    );
  }
}

/// Dark starry atmospheric brand header matching Image 2.
class _DarkBrandHeader extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    final double topInset = MediaQuery.paddingOf(context).top;
    return SizedBox(
      height: topInset + 116,
      child: Stack(
        fit: StackFit.expand,
        children: [
          const DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [
                  Color(0xFF0A0F1F),
                  Color(0xFF141D35),
                  Color(0xFF1F2A47),
                ],
              ),
            ),
          ),
          // Warm golden-pastel ambient glow on the right matching Image 2
          const DecoratedBox(
            decoration: BoxDecoration(
              gradient: RadialGradient(
                center: Alignment(0.55, 0.25),
                radius: 0.72,
                colors: [
                  Color(0x66F5D37A),
                  Color(0x33D8C0F6),
                  Color(0x00141D35),
                ],
                stops: [0.0, 0.45, 1.0],
              ),
            ),
          ),
          Positioned(
            left: 22,
            bottom: 26,
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  width: 30,
                  height: 30,
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(9),
                    border: Border.all(
                      color: Colors.white.withValues(alpha: 0.28),
                    ),
                  ),
                  child: const Icon(
                    Icons.folder_copy_rounded,
                    color: Color(0xFF95EAF0),
                    size: 17,
                  ),
                ),
                const SizedBox(width: 10),
                const Text(
                  'Smart Bookmark',
                  style: TextStyle(
                    fontSize: 19,
                    fontWeight: FontWeight.w800,
                    fontStyle: FontStyle.italic,
                    letterSpacing: -0.2,
                    color: Colors.white,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Crisp multi-color Google "G" mark rendered directly in Flutter.
class _GoogleLogoMark extends StatelessWidget {
  const _GoogleLogoMark({this.size = 20});

  final double size;

  @override
  Widget build(BuildContext context) {
    return CustomPaint(
      size: Size.square(size),
      painter: _GoogleGPainter(),
    );
  }
}

class _GoogleGPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final double stroke = size.width * 0.19;
    final Rect rect = Rect.fromLTWH(
      stroke / 2,
      stroke / 2,
      size.width - stroke,
      size.height - stroke,
    );
    Paint arcPaint(Color c) => Paint()
      ..color = c
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.butt;

    // Red top arc
    canvas.drawArc(rect, -2.55, 1.85, false, arcPaint(const Color(0xFFEA4335)));
    // Yellow left arc
    canvas.drawArc(rect, 2.55, 1.20, false, arcPaint(const Color(0xFFFBBC05)));
    // Green bottom arc
    canvas.drawArc(rect, 0.72, 1.85, false, arcPaint(const Color(0xFF34A853)));
    // Blue right arc
    canvas.drawArc(rect, -0.05, 0.85, false, arcPaint(const Color(0xFF4285F4)));

    // Blue horizontal bar
    final Paint bar = Paint()
      ..color = const Color(0xFF4285F4)
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.butt;
    final double midY = size.height / 2;
    canvas.drawLine(
      Offset(size.width * 0.52, midY),
      Offset(size.width * 0.94, midY),
      bar,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
