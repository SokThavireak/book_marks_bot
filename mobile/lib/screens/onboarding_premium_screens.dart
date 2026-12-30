import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../widgets/app_motion.dart';
import '../widgets/ui_kit.dart';

/// Post-login onboarding for NEW users:
/// 0) Minimalist monochrome intro ("smart bookmark." / "your personal link companion" + Begin)
/// 1) Role ("What is your role?")
/// 2) Purpose ("What will you use Smart Bookmark for?" — Work / Personal / Education)
/// 3) Hobbies ("What are your hobbies?")
/// 4) Favorites ("What are your favorites to save?")
/// 5) Premium offer page (Stoic-style Premium / Premium + AI paywall)
///
/// Returning (OLD) users bypass steps 0–4 and open [PremiumOfferScreen] directly.
class NewUserOnboardingScreen extends StatefulWidget {
  const NewUserOnboardingScreen({
    super.key,
    required this.store,
  });

  final LibraryStore store;

  @override
  State<NewUserOnboardingScreen> createState() =>
      _NewUserOnboardingScreenState();
}

class _NewUserOnboardingScreenState extends State<NewUserOnboardingScreen> {
  // 0 = intro, 1 = role, 2 = purpose, 3 = hobbies, 4 = favorites, 5 = premium
  int _step = 0;
  bool _movingForward = true;

  String? _selectedRole;
  final Set<String> _selectedPurposes = {'Personal'};
  final Set<String> _selectedHobbies = {};
  final Set<String> _selectedFavorites = {};

  static const List<({IconData icon, String label})> _roleOptions = [
    (icon: Icons.school_outlined, label: 'Student'),
    (icon: Icons.code_rounded, label: 'Developer'),
    (icon: Icons.brush_outlined, label: 'Designer'),
    (icon: Icons.science_outlined, label: 'Researcher'),
    (icon: Icons.campaign_outlined, label: 'Creator'),
    (icon: Icons.rocket_launch_outlined, label: 'Founder'),
    (icon: Icons.menu_book_outlined, label: 'Educator'),
    (icon: Icons.person_outline_rounded, label: 'Other'),
  ];

  static const List<({IconData icon, String label, String subtitle})>
      _purposeOptions = [
    (
      icon: Icons.work_outline_rounded,
      label: 'Work',
      subtitle: 'Docs, projects, tools & team references',
    ),
    (
      icon: Icons.favorite_border_rounded,
      label: 'Personal',
      subtitle: 'Reading lists, recipes, travel & daily finds',
    ),
    (
      icon: Icons.school_outlined,
      label: 'Education',
      subtitle: 'Courses, papers, tutorials & study notes',
    ),
  ];

  static const List<({IconData icon, String label})> _hobbyOptions = [
    (icon: Icons.auto_stories_outlined, label: 'Reading'),
    (icon: Icons.restaurant_outlined, label: 'Cooking'),
    (icon: Icons.flight_takeoff_rounded, label: 'Travel'),
    (icon: Icons.terminal_rounded, label: 'Coding'),
    (icon: Icons.camera_alt_outlined, label: 'Photography'),
    (icon: Icons.music_note_outlined, label: 'Music'),
    (icon: Icons.fitness_center_rounded, label: 'Fitness'),
    (icon: Icons.sports_esports_outlined, label: 'Gaming'),
    (icon: Icons.palette_outlined, label: 'Art & Design'),
    (icon: Icons.movie_outlined, label: 'Movies'),
  ];

  static const List<({IconData icon, String label})> _favoriteOptions = [
    (icon: Icons.article_outlined, label: 'Articles & Blogs'),
    (icon: Icons.play_circle_outline_rounded, label: 'Videos & Reels'),
    (icon: Icons.integration_instructions_outlined, label: 'Tutorials & Docs'),
    (icon: Icons.ramen_dining_outlined, label: 'Recipes'),
    (icon: Icons.auto_awesome_outlined, label: 'Design Inspo'),
    (icon: Icons.description_outlined, label: 'Research Papers'),
    (icon: Icons.psychology_outlined, label: 'AI Tools'),
    (icon: Icons.map_outlined, label: 'Travel Guides'),
    (icon: Icons.shopping_bag_outlined, label: 'Shopping & Deals'),
    (icon: Icons.podcasts_outlined, label: 'Podcasts'),
  ];

  void _finishToLibrary() {
    widget.store.saveOnboardingProfile(
      role: _selectedRole,
      purposes: _selectedPurposes.toList(),
      hobbies: _selectedHobbies.toList(),
      favorites: _selectedFavorites.toList(),
    );
    widget.store.setAuthWelcomeDismissed(true);
    if (Navigator.of(context).canPop()) {
      Navigator.of(context).pop();
    }
  }

  void _openPremiumStep() {
    widget.store.saveOnboardingProfile(
      role: _selectedRole,
      purposes: _selectedPurposes.toList(),
      hobbies: _selectedHobbies.toList(),
      favorites: _selectedFavorites.toList(),
    );
    setState(() {
      _movingForward = true;
      _step = 5;
    });
  }

  void _nextStep() {
    if (_step < 4) {
      setState(() {
        _movingForward = true;
        _step += 1;
      });
    } else {
      _openPremiumStep();
    }
  }

  void _prevStep() {
    if (_step > 0) {
      setState(() {
        _movingForward = false;
        _step -= 1;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final Widget body = _step == 5
        ? PremiumOfferScreen(
            key: const ValueKey<String>('onboarding_premium'),
            store: widget.store,
            onClose: _finishToLibrary,
          )
        : Scaffold(
            key: ValueKey<int>(_step),
            backgroundColor: const Color(0xFFF5F5F7),
            body: SafeArea(
              child: switch (_step) {
                0 => _buildIntroStep(),
                1 => _buildQuestionFrame(
                    stepIndex: 1,
                    title: 'What is your role?',
                    subtitle:
                        'Helps tailor your default folders and suggestions.',
                    ctaLabel: 'Continue',
                    content: _buildRoleGrid(),
                  ),
                2 => _buildQuestionFrame(
                    stepIndex: 2,
                    title: 'How will you use\nSmart Bookmark?',
                    subtitle: 'Choose one or more purposes.',
                    ctaLabel: 'Continue',
                    content: _buildPurposeList(),
                  ),
                3 => _buildQuestionFrame(
                    stepIndex: 3,
                    title: 'What are your\nhobbies?',
                    subtitle: 'Pick topics you enjoy exploring.',
                    ctaLabel: 'Continue',
                    content: _buildChipSelector(
                      options: _hobbyOptions,
                      selected: _selectedHobbies,
                    ),
                  ),
                _ => _buildQuestionFrame(
                    stepIndex: 4,
                    title: 'What are your\nfavorites to save?',
                    subtitle: 'Choose the kinds of links you collect most.',
                    ctaLabel: 'Save & Finish',
                    content: _buildChipSelector(
                      options: _favoriteOptions,
                      selected: _selectedFavorites,
                    ),
                  ),
              },
            ),
          );

    return DirectionalSlideSwitcher(
      forward: _movingForward,
      duration: const Duration(milliseconds: 300),
      child: body,
    ).browserTheme(const Color(0xFFF5F5F7));
  }

  /// Step 0: Minimal monochrome intro screen (Stoic Screen 1 reference)
  Widget _buildIntroStep() {
    return Padding(
      key: const ValueKey<String>('new_user_intro'),
      padding: const EdgeInsets.fromLTRB(26, 10, 26, 26),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Align(
            alignment: Alignment.centerRight,
            child: IconButton(
              onPressed: _openPremiumStep,
              icon: const Icon(
                Icons.close_rounded,
                size: 22,
                color: Color(0xFF44444A),
              ),
              tooltip: 'Skip',
            ),
          ),
          const SizedBox(height: 28),
          const Text(
            'smart bookmark.',
            textAlign: TextAlign.center,
            style: TextStyle(
              fontSize: 30,
              fontWeight: FontWeight.w800,
              letterSpacing: -0.7,
              color: kNearBlack,
            ),
          ),
          const SizedBox(height: 12),
          const Text(
            'your personal link\ncompanion',
            textAlign: TextAlign.center,
            style: TextStyle(
              fontSize: 18,
              fontWeight: FontWeight.w400,
              height: 1.35,
              color: Color(0xFF2C2C30),
            ),
          ),
          const Expanded(
            child: Center(
              child: SizedBox(
                width: 240,
                height: 250,
                child: CustomPaint(
                  painter: _MinimalBookmarkLineArtPainter(),
                ),
              ),
            ),
          ),
          SizedBox(
            height: 54,
            child: ElevatedButton(
              onPressed: () => setState(() => _step = 1),
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF141416),
                foregroundColor: Colors.white,
                elevation: 0,
                shape: const StadiumBorder(),
              ),
              child: const Text(
                'Begin',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w600,
                  color: Colors.white,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  /// Shared Stoic monochrome questionnaire shell for Steps 1–4.
  Widget _buildQuestionFrame({
    required int stepIndex,
    required String title,
    required String subtitle,
    required String ctaLabel,
    required Widget content,
  }) {
    return Padding(
      key: ValueKey<String>('question_$stepIndex'),
      padding: const EdgeInsets.fromLTRB(24, 12, 24, 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Top bar: Back circle + animated progress bar + Skip
          Row(
            children: [
              _CircleIconAction(
                icon: Icons.chevron_left_rounded,
                onTap: _prevStep,
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  children: [
                    ClipRRect(
                      borderRadius: BorderRadius.circular(999),
                      child: LinearProgressIndicator(
                        value: stepIndex / 4.0,
                        minHeight: 5,
                        backgroundColor: Colors.black.withValues(alpha: 0.08),
                        color: const Color(0xFF141416),
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      '$stepIndex of 4',
                      style: const TextStyle(
                        fontSize: 11.5,
                        fontWeight: FontWeight.w600,
                        color: Color(0xFF70707A),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 14),
              TextButton(
                onPressed: _openPremiumStep,
                style: TextButton.styleFrom(
                  foregroundColor: const Color(0xFF55555E),
                  padding: const EdgeInsets.symmetric(horizontal: 6),
                  minimumSize: const Size(44, 36),
                ),
                child: const Text(
                  'Skip',
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 24),

          Text(
            title,
            style: const TextStyle(
              fontSize: 27,
              fontWeight: FontWeight.w800,
              height: 1.16,
              letterSpacing: -0.5,
              color: kNearBlack,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            subtitle,
            style: const TextStyle(
              fontSize: 14.5,
              height: 1.35,
              color: Color(0xFF666670),
            ),
          ),
          const SizedBox(height: 22),

          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsets.only(bottom: 16),
              child: content,
            ),
          ),

          const SizedBox(height: 12),
          SizedBox(
            height: 54,
            child: ElevatedButton(
              onPressed: _nextStep,
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF141416),
                foregroundColor: Colors.white,
                elevation: 0,
                shape: const StadiumBorder(),
              ),
              child: Text(
                ctaLabel,
                style: const TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w600,
                  color: Colors.white,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  /// Step 1: 2-column role cards
  Widget _buildRoleGrid() {
    return GridView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemCount: _roleOptions.length,
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        crossAxisSpacing: 12,
        mainAxisSpacing: 12,
        childAspectRatio: 1.65,
      ),
      itemBuilder: (context, index) {
        final item = _roleOptions[index];
        final bool selected = _selectedRole == item.label;
        return GestureDetector(
          onTap: () => setState(() => _selectedRole = item.label),
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 170),
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            decoration: BoxDecoration(
              color: selected ? const Color(0xFF141416) : Colors.white,
              borderRadius: BorderRadius.circular(18),
              border: Border.all(
                color: selected
                    ? const Color(0xFF141416)
                    : Colors.black.withValues(alpha: 0.06),
              ),
              boxShadow: const [
                BoxShadow(
                  color: Color(0x0E000000),
                  blurRadius: 12,
                  offset: Offset(0, 4),
                ),
              ],
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Icon(
                  item.icon,
                  size: 24,
                  color: selected ? Colors.white : kNearBlack,
                ),
                Text(
                  item.label,
                  style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                    color: selected ? Colors.white : kNearBlack,
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  /// Step 2: Large tactile Work / Personal / Education cards
  Widget _buildPurposeList() {
    return Column(
      children: [
        for (final item in _purposeOptions) ...[
          Builder(
            builder: (context) {
              final bool selected = _selectedPurposes.contains(item.label);
              return Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: GestureDetector(
                  onTap: () {
                    setState(() {
                      if (selected) {
                        _selectedPurposes.remove(item.label);
                      } else {
                        _selectedPurposes.add(item.label);
                      }
                    });
                  },
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 170),
                    padding: const EdgeInsets.symmetric(
                      horizontal: 18,
                      vertical: 18,
                    ),
                    decoration: BoxDecoration(
                      color: selected ? const Color(0xFF141416) : Colors.white,
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(
                        color: selected
                            ? const Color(0xFF141416)
                            : Colors.black.withValues(alpha: 0.06),
                      ),
                      boxShadow: const [
                        BoxShadow(
                          color: Color(0x0F000000),
                          blurRadius: 12,
                          offset: Offset(0, 4),
                        ),
                      ],
                    ),
                    child: Row(
                      children: [
                        Container(
                          width: 44,
                          height: 44,
                          decoration: BoxDecoration(
                            color: selected
                                ? Colors.white.withValues(alpha: 0.14)
                                : const Color(0xFFF3F3F6),
                            borderRadius: BorderRadius.circular(13),
                          ),
                          child: Icon(
                            item.icon,
                            size: 23,
                            color: selected ? Colors.white : kNearBlack,
                          ),
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                item.label,
                                style: TextStyle(
                                  fontSize: 16.5,
                                  fontWeight: FontWeight.w700,
                                  color: selected ? Colors.white : kNearBlack,
                                ),
                              ),
                              const SizedBox(height: 3),
                              Text(
                                item.subtitle,
                                style: TextStyle(
                                  fontSize: 13,
                                  height: 1.3,
                                  color: selected
                                      ? Colors.white.withValues(alpha: 0.78)
                                      : const Color(0xFF6B6B75),
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 10),
                        Icon(
                          selected
                              ? Icons.check_circle_rounded
                              : Icons.radio_button_unchecked_rounded,
                          size: 22,
                          color: selected
                              ? Colors.white
                              : Colors.black.withValues(alpha: 0.2),
                        ),
                      ],
                    ),
                  ),
                ),
              );
            },
          ),
        ],
      ],
    );
  }

  /// Steps 3 & 4: Selectable monochrome tactile chip wrap with icons
  Widget _buildChipSelector({
    required List<({IconData icon, String label})> options,
    required Set<String> selected,
  }) {
    return Wrap(
      spacing: 10,
      runSpacing: 10,
      children: [
        for (final item in options)
          Builder(
            builder: (context) {
              final bool isOn = selected.contains(item.label);
              return GestureDetector(
                onTap: () {
                  setState(() {
                    if (isOn) {
                      selected.remove(item.label);
                    } else {
                      selected.add(item.label);
                    }
                  });
                },
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 160),
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 12,
                  ),
                  decoration: BoxDecoration(
                    color: isOn ? const Color(0xFF141416) : Colors.white,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(
                      color: isOn
                          ? const Color(0xFF141416)
                          : Colors.black.withValues(alpha: 0.07),
                    ),
                    boxShadow: const [
                      BoxShadow(
                        color: Color(0x0D000000),
                        blurRadius: 10,
                        offset: Offset(0, 3),
                      ),
                    ],
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        item.icon,
                        size: 18,
                        color: isOn ? Colors.white : kNearBlack,
                      ),
                      const SizedBox(width: 8),
                      Text(
                        item.label,
                        style: TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                          color: isOn ? Colors.white : kNearBlack,
                        ),
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
      ],
    );
  }
}

/// Stoic-inspired Premium / Premium + AI paywall screen.
/// Shown directly after login for returning users, and at the end of onboarding
/// for new users (also accessible anytime from Settings).
class PremiumOfferScreen extends StatefulWidget {
  const PremiumOfferScreen({
    super.key,
    required this.store,
    this.openedFromSettings = false,
    this.onClose,
  });

  final LibraryStore store;
  final bool openedFromSettings;
  final VoidCallback? onClose;

  @override
  State<PremiumOfferScreen> createState() => _PremiumOfferScreenState();
}

class _PremiumOfferScreenState extends State<PremiumOfferScreen> {
  bool _includeAi = true;

  static const LinearGradient _aiGradient = LinearGradient(
    begin: Alignment.centerLeft,
    end: Alignment.centerRight,
    colors: [
      Color(0xFF6A7EB8),
      Color(0xFF8C73A8),
      Color(0xFFB37494),
    ],
  );

  void _closeToApp() {
    widget.store.setAuthWelcomeDismissed(true);
    if (widget.onClose != null) {
      widget.onClose!();
      return;
    }
    if (Navigator.of(context).canPop()) {
      Navigator.of(context).pop();
    }
  }

  void _startTrial() {
    final String planName = _includeAi ? 'Premium + AI' : 'Premium';
    showAppSnackBar(
      context,
      '$planName free trial preview selected. Billing setup is not active yet.',
    );
    _closeToApp();
  }

  @override
  Widget build(BuildContext context) {
    final List<({IconData icon, String title, String body, bool isAi})> features =
        _includeAi
            ? const [
                (
                  icon: Icons.auto_fix_high_rounded,
                  title: 'Smart Link Analysis',
                  body:
                      'Automatically detect topics, suggest folders, and generate clean tags when saving links.',
                  isAi: true,
                ),
                (
                  icon: Icons.lightbulb_outline_rounded,
                  title: 'Ask My Library',
                  body:
                      'Use AI to search your saved bookmarks, uncover patterns, and jump straight to answers.',
                  isAi: true,
                ),
                (
                  icon: Icons.notifications_active_outlined,
                  title: 'Smart Notifications',
                  body:
                      'Schedule read-later reminders synced seamlessly with @ThavireakBookmarkBot.',
                  isAi: false,
                ),
                (
                  icon: Icons.folder_copy_outlined,
                  title: 'Unlimited Folders & Cloud Sync',
                  body:
                      'Keep nested pastel folders, tags, and notes backed up across phone, web, and Telegram.',
                  isAi: false,
                ),
              ]
            : const [
                (
                  icon: Icons.folder_copy_outlined,
                  title: 'Unlimited Folders & Subfolders',
                  body:
                      'Organize all your research, reading lists, and recipes with unlimited nested folders.',
                  isAi: false,
                ),
                (
                  icon: Icons.notifications_active_outlined,
                  title: 'Smart Read-Later Reminders',
                  body:
                      'Receive private scheduled reminders right on your phone and Telegram bot.',
                  isAi: false,
                ),
                (
                  icon: Icons.share_outlined,
                  title: 'Rich Share Links & Batch Save',
                  body:
                      'Save multiple links in one tap and share curated collections with expiring private links.',
                  isAi: false,
                ),
              ];

    return Scaffold(
      backgroundColor: const Color(0xFFF3F2F6),
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Scrollable top section: toggle, headline, feature card
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.fromLTRB(22, 12, 22, 20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    // Segmented "Premium" | "Premium + AI" pill + top-right X
                    Row(
                      children: [
                        const SizedBox(width: 34),
                        Expanded(
                          child: Center(
                            child: Container(
                              padding: const EdgeInsets.all(4),
                              decoration: BoxDecoration(
                                color: Colors.white,
                                borderRadius: BorderRadius.circular(999),
                                boxShadow: const [
                                  BoxShadow(
                                    color: Color(0x0D000000),
                                    blurRadius: 10,
                                    offset: Offset(0, 2),
                                  ),
                                ],
                              ),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  _PlanToggleChip(
                                    label: 'Premium',
                                    selected: !_includeAi,
                                    gradient: null,
                                    onTap: () =>
                                        setState(() => _includeAi = false),
                                  ),
                                  _PlanToggleChip(
                                    label: 'Premium + AI',
                                    selected: _includeAi,
                                    gradient: _aiGradient,
                                    onTap: () =>
                                        setState(() => _includeAi = true),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                        SizedBox(
                          width: 34,
                          height: 34,
                          child: IconButton(
                            padding: EdgeInsets.zero,
                            onPressed: _closeToApp,
                            tooltip: 'Close',
                            icon: const Icon(
                              Icons.close_rounded,
                              size: 22,
                              color: Color(0xFF33333A),
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 24),

                    // Bold headline matching Stoic Image 2
                    const MotionReveal(
                      delayMs: 40,
                      offset: Offset(0, 14),
                      child: Text(
                        'Organize smarter\nwith Smart Bookmark.',
                        style: TextStyle(
                          fontSize: 27,
                          fontWeight: FontWeight.w800,
                          height: 1.18,
                          letterSpacing: -0.5,
                          color: kNearBlack,
                        ),
                      ),
                    ),
                    const SizedBox(height: 10),
                    MotionReveal(
                      delayMs: 90,
                      offset: const Offset(0, 12),
                      child: Text.rich(
                        TextSpan(
                          style: const TextStyle(
                            fontSize: 15,
                            height: 1.38,
                            color: Color(0xFF666670),
                            fontFamily: 'Roboto',
                          ),
                          children: [
                            const TextSpan(text: 'with '),
                            TextSpan(
                              text: _includeAi ? '37% off' : '30% off',
                              style: const TextStyle(
                                fontWeight: FontWeight.w700,
                                color: Color(0xFF8C649B),
                              ),
                            ),
                            const TextSpan(
                              text: " on Smart Bookmark's\npremium features.",
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 22),

                    // Crisp white grouped feature card with smooth plan switcher
                    MotionReveal(
                      delayMs: 140,
                      offset: const Offset(0, 18),
                      child: DirectionalSlideSwitcher(
                        forward: _includeAi,
                        duration: const Duration(milliseconds: 260),
                        child: Container(
                          key: ValueKey<bool>(_includeAi),
                          decoration: BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.circular(22),
                            boxShadow: const [
                              BoxShadow(
                                color: Color(0x0C000000),
                                blurRadius: 16,
                                offset: Offset(0, 4),
                              ),
                            ],
                          ),
                          child: Column(
                            children: [
                              for (int i = 0; i < features.length; i++) ...[
                                if (i > 0)
                                  Padding(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 18,
                                    ),
                                    child: Container(
                                      height: 1,
                                      color:
                                          Colors.black.withValues(alpha: 0.06),
                                    ),
                                  ),
                                Padding(
                                  padding: const EdgeInsets.fromLTRB(
                                    18,
                                    18,
                                    16,
                                    18,
                                  ),
                                  child: Row(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.center,
                                    children: [
                                      SizedBox(
                                        width: 34,
                                        child: Icon(
                                          features[i].icon,
                                          size: 26,
                                          color: kNearBlack,
                                        ),
                                      ),
                                      const SizedBox(width: 14),
                                      Expanded(
                                        child: Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.start,
                                          children: [
                                            Text(
                                              features[i].title,
                                              style: const TextStyle(
                                                fontSize: 15,
                                                fontWeight: FontWeight.w700,
                                                color: kNearBlack,
                                              ),
                                            ),
                                            const SizedBox(height: 4),
                                            Text(
                                              features[i].body,
                                              style: const TextStyle(
                                                fontSize: 13,
                                                height: 1.35,
                                                color: Color(0xFF6B6B75),
                                              ),
                                            ),
                                          ],
                                        ),
                                      ),
                                      if (features[i].isAi) ...[
                                        const SizedBox(width: 10),
                                        Container(
                                          padding: const EdgeInsets.symmetric(
                                            horizontal: 11,
                                            vertical: 5,
                                          ),
                                          decoration: BoxDecoration(
                                            color: const Color(0xFF8B659C),
                                            borderRadius:
                                                BorderRadius.circular(999),
                                          ),
                                          child: const Text(
                                            'AI',
                                            style: TextStyle(
                                              fontSize: 11.5,
                                              fontWeight: FontWeight.w700,
                                              color: Colors.white,
                                            ),
                                          ),
                                        ),
                                      ],
                                    ],
                                  ),
                                ),
                              ],
                            ],
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),

            // Pinned crisp white rounded bottom pricing & CTA sheet
            Container(
              padding: EdgeInsets.fromLTRB(
                24,
                20,
                24,
                MediaQuery.paddingOf(context).bottom + 18,
              ),
              decoration: const BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
                boxShadow: [
                  BoxShadow(
                    color: Color(0x14000000),
                    blurRadius: 20,
                    offset: Offset(0, -4),
                  ),
                ],
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    _includeAi
                        ? '\$49.99 annually (\$4.16/month)'
                        : '\$29.99 annually (\$2.50/month)',
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                      color: kNearBlack,
                    ),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    _includeAi
                        ? '+ sync across mobile, web & Telegram'
                        : '+ unlimited folders & Telegram reminders',
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 12.5,
                      color: Color(0xFF55555E),
                    ),
                  ),
                  const SizedBox(height: 16),

                  // Gradient pill CTA: "Start Your Free Trial"
                  SizedBox(
                    width: double.infinity,
                    height: 54,
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        gradient: _includeAi ? _aiGradient : null,
                        color: _includeAi ? null : const Color(0xFF141416),
                        borderRadius: BorderRadius.circular(999),
                        boxShadow: const [
                          BoxShadow(
                            color: Color(0x226A7EB8),
                            blurRadius: 12,
                            offset: Offset(0, 4),
                          ),
                        ],
                      ),
                      child: Material(
                        color: Colors.transparent,
                        borderRadius: BorderRadius.circular(999),
                        child: InkWell(
                          onTap: _startTrial,
                          borderRadius: BorderRadius.circular(999),
                          child: const Center(
                            child: Text(
                              'Start Your Free Trial',
                              style: TextStyle(
                                fontSize: 16,
                                fontWeight: FontWeight.w700,
                                color: Colors.white,
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 12),
                  const Text(
                    'No payment now.',
                    style: TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.w700,
                      color: kNearBlack,
                    ),
                  ),
                  const SizedBox(height: 2),
                  const Text(
                    'Cancel anytime',
                    style: TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.w500,
                      color: Color(0xFF44444C),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    ).browserTheme(const Color(0xFFF3F2F6));
  }
}

class _PlanToggleChip extends StatelessWidget {
  const _PlanToggleChip({
    required this.label,
    required this.selected,
    required this.gradient,
    required this.onTap,
  });

  final String label;
  final bool selected;
  final LinearGradient? gradient;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 200),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        decoration: BoxDecoration(
          gradient: selected ? gradient : null,
          color: selected && gradient == null ? const Color(0xFF141416) : null,
          borderRadius: BorderRadius.circular(999),
        ),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w600,
            color: selected ? Colors.white : const Color(0xFF33333A),
          ),
        ),
      ),
    );
  }
}

class _CircleIconAction extends StatelessWidget {
  const _CircleIconAction({
    required this.icon,
    required this.onTap,
  });

  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.white,
      shape: const CircleBorder(),
      child: InkWell(
        onTap: onTap,
        customBorder: const CircleBorder(),
        child: SizedBox(
          width: 38,
          height: 38,
          child: Icon(icon, size: 19, color: kNearBlack),
        ),
      ),
    );
  }
}

/// Minimalist continuous-line monochrome illustration (Stoic aesthetic) showing
/// layered folder curves and a bookmark ribbon resting in calm balance.
class _MinimalBookmarkLineArtPainter extends CustomPainter {
  const _MinimalBookmarkLineArtPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final Paint stroke = Paint()
      ..color = const Color(0xFF1A1A1E)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.0
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    final Paint fill = Paint()
      ..color = const Color(0xFF1A1A1E)
      ..style = PaintingStyle.fill;

    // Gentle organic sweep curve (like the Stoic editorial line)
    final Path sweep = Path()
      ..moveTo(size.width * 0.14, size.height * 0.88)
      ..cubicTo(
        size.width * 0.22,
        size.height * 0.56,
        size.width * 0.62,
        size.height * 0.56,
        size.width * 0.72,
        size.height * 0.20,
      );
    canvas.drawPath(sweep, stroke);

    // Delicate open folder outline floating gently above the curve
    final Path folder = Path()
      ..moveTo(size.width * 0.28, size.height * 0.36)
      ..lineTo(size.width * 0.44, size.height * 0.36)
      ..quadraticBezierTo(
        size.width * 0.48,
        size.height * 0.36,
        size.width * 0.51,
        size.height * 0.40,
      )
      ..lineTo(size.width * 0.78, size.height * 0.40)
      ..quadraticBezierTo(
        size.width * 0.84,
        size.height * 0.40,
        size.width * 0.84,
        size.height * 0.46,
      )
      ..lineTo(size.width * 0.84, size.height * 0.68)
      ..quadraticBezierTo(
        size.width * 0.84,
        size.height * 0.74,
        size.width * 0.78,
        size.height * 0.74,
      )
      ..lineTo(size.width * 0.30, size.height * 0.74)
      ..quadraticBezierTo(
        size.width * 0.24,
        size.height * 0.74,
        size.width * 0.24,
        size.height * 0.68,
      )
      ..lineTo(size.width * 0.24, size.height * 0.42)
      ..quadraticBezierTo(
        size.width * 0.24,
        size.height * 0.36,
        size.width * 0.28,
        size.height * 0.36,
      );
    canvas.drawPath(folder, stroke);

    // Solid black minimalist bookmark ribbon silhouette perched neatly
    final Path ribbon = Path()
      ..moveTo(size.width * 0.46, size.height * 0.40)
      ..lineTo(size.width * 0.59, size.height * 0.40)
      ..lineTo(size.width * 0.59, size.height * 0.61)
      ..lineTo(size.width * 0.525, size.height * 0.55)
      ..lineTo(size.width * 0.46, size.height * 0.61)
      ..close();
    canvas.drawPath(ribbon, fill);

    // Small minimal star sparkle above right
    final Offset spark = Offset(size.width * 0.77, size.height * 0.26);
    canvas.drawLine(
      Offset(spark.dx - 6, spark.dy),
      Offset(spark.dx + 6, spark.dy),
      stroke,
    );
    canvas.drawLine(
      Offset(spark.dx, spark.dy - 6),
      Offset(spark.dx, spark.dy + 6),
      stroke,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
