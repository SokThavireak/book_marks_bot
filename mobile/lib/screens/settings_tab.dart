import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../services/external_services.dart';
import '../widgets/app_motion.dart';
import '../widgets/skeleton_loading.dart';
import '../widgets/ui_kit.dart';
import 'auth_screens.dart';
import 'onboarding_premium_screens.dart';

class SettingsTab extends StatefulWidget {
  const SettingsTab({super.key, required this.store});

  final LibraryStore store;

  @override
  State<SettingsTab> createState() => _SettingsTabState();
}

class _SettingsTabState extends State<SettingsTab> {
  static const List<String> _timezones = [
    'UTC+07:00',
    'UTC',
    'UTC-08:00',
    'UTC-05:00',
    'UTC+01:00',
    'UTC+08:00',
    'UTC+09:00',
  ];

  static const List<String> _languages = [
    'English',
    'ភាសាខ្មែរ',
    '中文',
  ];

  String _selectedLanguage = 'English';
  bool _checking = false;
  TelegramLinkChallenge? _activeChallenge;
  String? _linkError;

  Future<void> _refreshStatus() async {
    setState(() {
      _checking = true;
      _linkError = null;
    });
    final BackendStatusResult result =
        await widget.store.refreshBackendStatus();
    if (!mounted) return;
    setState(() => _checking = false);
    showAppSnackBar(context, result.message);
  }

  Future<void> _startTelegramConnect() async {
    setState(() => _linkError = null);
    try {
      final TelegramLinkChallenge challenge =
          await widget.store.requestTelegramLink();
      if (!mounted) return;
      setState(() => _activeChallenge = challenge);
      await widget.store.linkService.openUrl(challenge.botLink);
    } on StateError catch (e) {
      if (!mounted) return;
      setState(() => _linkError = e.message);
      showAppSnackBar(context, e.message);
    } catch (_) {
      if (!mounted) return;
      const String msg = 'Could not reach Telegram linking service.';
      setState(() => _linkError = msg);
      showAppSnackBar(context, msg);
    }
  }

  Future<void> _disconnect() async {
    await widget.store.disconnectBackendAndTelegram();
    if (!mounted) return;
    setState(() {
      _activeChallenge = null;
      _linkError = null;
    });
    showAppSnackBar(context, 'Disconnected. Local mode remains active.');
  }

  void _openLoginPage() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => AuthWelcomeScreen(
          store: widget.store,
          isModalRoute: true,
        ),
      ),
    );
  }

  Future<void> _confirmLogOut() async {
    final bool? confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        title: const Text(
          'Log out?',
          style: TextStyle(fontWeight: FontWeight.w700, color: kNearBlack),
        ),
        content: const Text(
          'You will be returned to the login screen. Your locally saved bookmarks remain safe on this device.',
          style: TextStyle(fontSize: 14, height: 1.45, color: kMutedInk),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text(
              'Cancel',
              style: TextStyle(color: kMutedInk, fontWeight: FontWeight.w600),
            ),
          ),
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text(
              'Log out',
              style: TextStyle(
                color: Color(0xFFB72E32),
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    await widget.store.disconnectBackendAndTelegram(returnToWelcome: true);
    if (!mounted) return;
    setState(() {
      _activeChallenge = null;
      _linkError = null;
    });
  }

  void _openAccountSheet() {
    if (widget.store.preferences.accountUsername == null) {
      _openLoginPage();
      return;
    }
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (sheetContext) {
        final AppPreferences prefs = widget.store.preferences;
        return Padding(
          padding: EdgeInsets.fromLTRB(
            20,
            16,
            20,
            MediaQuery.viewInsetsOf(sheetContext).bottom + 24,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Center(
                child: Container(
                  width: 40,
                  height: 4,
                  decoration: BoxDecoration(
                    color: Colors.black.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(2),
                  ),
                ),
              ),
              const SizedBox(height: 16),
              const Text(
                'Connected Account',
                style: TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.w700,
                  color: kNearBlack,
                ),
              ),
              const SizedBox(height: 10),
              Text(
                'Signed in as ${prefs.accountUsername}',
                style: const TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.w600,
                  color: kNearBlack,
                ),
              ),
              const SizedBox(height: 16),
              AppActionButton(
                label: 'Log out',
                destructive: true,
                onPressed: () async {
                  Navigator.of(sheetContext).pop();
                  await _confirmLogOut();
                },
              ),
            ],
          ),
        );
      },
    );
  }

  void _openTelegramSheet() {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (sheetContext) {
        return AnimatedBuilder(
          animation: widget.store,
          builder: (sheetContext, _) {
            final AppPreferences prefs = widget.store.preferences;
            return Padding(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Center(
                    child: Container(
                      width: 40,
                      height: 4,
                      decoration: BoxDecoration(
                        color: Colors.black.withValues(alpha: 0.14),
                        borderRadius: BorderRadius.circular(2),
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),
                  const Text(
                    'Telegram Bot',
                    style: TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.w700,
                      color: kNearBlack,
                    ),
                  ),
                  const SizedBox(height: 6),
                  if (_checking)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 4),
                      child: ShimmerBox(width: 210, height: 14),
                    )
                  else
                    Text(
                      prefs.telegramConnected
                          ? 'Connected as @${prefs.telegramUsername ?? 'telegram'}'
                          : prefs.telegramStatusMessage,
                      style: const TextStyle(fontSize: 13, color: kMutedInk),
                    ),
                  if (_linkError != null) ...[
                    const SizedBox(height: 8),
                    Text(
                      _linkError!,
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        color: Color(0xFFB72E32),
                      ),
                    ),
                  ],
                  if (_activeChallenge != null) ...[
                    const SizedBox(height: 12),
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF6F3FA),
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Confirm in @ThavireakBookmarkBot within ${_activeChallenge!.expiresInMinutes} min:',
                            style: const TextStyle(
                              fontSize: 12,
                              color: kNearBlack,
                            ),
                          ),
                          const SizedBox(height: 4),
                          SelectableText(
                            _activeChallenge!.botCommand,
                            style: const TextStyle(
                              fontSize: 13,
                              fontWeight: FontWeight.w700,
                              color: kNearBlack,
                            ),
                          ),
                          const SizedBox(height: 8),
                          AppActionButton(
                            label: 'Copy command',
                            compact: true,
                            onPressed: () async {
                              await Clipboard.setData(
                                ClipboardData(
                                  text: _activeChallenge!.botCommand,
                                ),
                              );
                              if (mounted) {
                                showAppSnackBar(context, 'Command copied.');
                              }
                            },
                          ),
                        ],
                      ),
                    ),
                  ],
                  const SizedBox(height: 14),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      AppActionButton(
                        label: _checking ? 'Checking...' : 'Check status',
                        compact: true,
                        onPressed: _checking ? null : _refreshStatus,
                      ),
                      if (!prefs.telegramConnected)
                        AppActionButton(
                          label: 'Connect Telegram',
                          primary: true,
                          compact: true,
                          onPressed: _startTelegramConnect,
                        )
                      else
                        AppActionButton(
                          label: 'Disconnect',
                          destructive: true,
                          compact: true,
                          onPressed: _disconnect,
                        ),
                    ],
                  ),
                  const SizedBox(height: 14),
                  const Text(
                    '• Send or forward links to save automatically.\n'
                    '• Paste multiple links for a batch summary.\n'
                    '• Use Read later reminders for private delivery.\n'
                    '• Bot credentials stay securely on your server.',
                    style: TextStyle(
                      fontSize: 12,
                      height: 1.45,
                      color: kMutedInk,
                    ),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  void _openReminderPrefsSheet() {
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (sheetContext) {
        return AnimatedBuilder(
          animation: widget.store,
          builder: (sheetContext, _) {
            final AppPreferences prefs = widget.store.preferences;
            return Padding(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Center(
                    child: Container(
                      width: 40,
                      height: 4,
                      decoration: BoxDecoration(
                        color: Colors.black.withValues(alpha: 0.14),
                        borderRadius: BorderRadius.circular(2),
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),
                  const Text(
                    'Notification Preferences',
                    style: TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.w700,
                      color: kNearBlack,
                    ),
                  ),
                  const SizedBox(height: 12),
                  const Text(
                    'Default delivery channel',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: kMutedInk,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final ReminderChannel ch in ReminderChannel.values)
                        AppActionButton(
                          label: ch.label,
                          primary: prefs.preferredChannel == ch,
                          compact: true,
                          onPressed: () {
                            widget.store.updatePreferences(
                              preferredChannel: ch,
                            );
                          },
                        ),
                    ],
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  void _openPickerSheet({
    required String title,
    required List<String> options,
    required String selected,
    required ValueChanged<String> onSelected,
  }) {
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (sheetContext) {
        return Padding(
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Center(
                child: Container(
                  width: 40,
                  height: 4,
                  decoration: BoxDecoration(
                    color: Colors.black.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(2),
                  ),
                ),
              ),
              const SizedBox(height: 14),
              Text(
                title,
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                  color: kNearBlack,
                ),
              ),
              const SizedBox(height: 8),
              for (final String opt in options)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(
                    opt,
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight:
                          opt == selected ? FontWeight.w700 : FontWeight.w400,
                      color: kNearBlack,
                    ),
                  ),
                  trailing: opt == selected
                      ? const Icon(Icons.check_rounded, color: kNearBlack)
                      : null,
                  onTap: () {
                    onSelected(opt);
                    Navigator.of(sheetContext).pop();
                  },
                ),
            ],
          ),
        );
      },
    );
  }

  void _showInfoDialog(String title, String body) {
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
    return AnimatedBuilder(
      animation: widget.store,
      builder: (context, _) {
        final AppPreferences prefs = widget.store.preferences;
        final String displayName = prefs.accountUsername ?? 'Smart Bookmark';
        final String displaySub = prefs.accountUsername != null
            ? (prefs.telegramConnected
                ? '@${prefs.telegramUsername ?? 'telegram'} · Connected'
                : 'Signed in · Tap to manage account')
            : 'Tap to sign in & sync with dashboard';
        final String avatarInitial =
            displayName.isNotEmpty ? displayName[0].toUpperCase() : 'S';

        return SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 14, 20, 112),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Centered clean "My Settings" header matching reference
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 8),
                child: Text(
                  'My Settings',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.w700,
                    letterSpacing: -0.3,
                    color: kNearBlack,
                  ),
                ),
              ),
              const SizedBox(height: 14),

              // Profile / Account card
              MotionReveal(
                delayMs: 30,
                child: _SettingsCard(
                  child: InkWell(
                    onTap: _openAccountSheet,
                    borderRadius: BorderRadius.circular(18),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 14,
                      ),
                      child: Row(
                        children: [
                          Container(
                            width: 48,
                            height: 48,
                            alignment: Alignment.center,
                            decoration: const BoxDecoration(
                              shape: BoxShape.circle,
                              gradient: LinearGradient(
                                begin: Alignment.topLeft,
                                end: Alignment.bottomRight,
                                colors: [Color(0xFF95EAF0), Color(0xFFD8C0F6)],
                              ),
                            ),
                            child: Text(
                              avatarInitial,
                              style: const TextStyle(
                                fontSize: 20,
                                fontWeight: FontWeight.w700,
                                color: kNearBlack,
                              ),
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  displayName,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontSize: 16,
                                    fontWeight: FontWeight.w700,
                                    color: kNearBlack,
                                  ),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  displaySub,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontSize: 13,
                                    color: kMutedInk,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const Icon(
                            Icons.chevron_right_rounded,
                            color: kMutedInk,
                            size: 22,
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 14),

              // Feature Hero Banner (Telegram Bot connection status)
              MotionReveal(
                delayMs: 90,
                child: Material(
                  color: Colors.transparent,
                  borderRadius: BorderRadius.circular(18),
                  child: InkWell(
                    onTap: _openTelegramSheet,
                    borderRadius: BorderRadius.circular(18),
                    child: Ink(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 16,
                      ),
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(18),
                        gradient: const LinearGradient(
                          begin: Alignment.topLeft,
                          end: Alignment.bottomRight,
                          colors: [
                            Color(0xFF3E6B48),
                            Color(0xFF6B8F56),
                          ],
                        ),
                        boxShadow: const [
                          BoxShadow(
                            color: Color(0x1E000000),
                            blurRadius: 14,
                            offset: Offset(0, 5),
                          ),
                        ],
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  prefs.telegramConnected
                                      ? 'Telegram Connected'
                                      : 'Connect Telegram Bot',
                                  style: const TextStyle(
                                    fontSize: 17,
                                    fontWeight: FontWeight.w800,
                                    color: Colors.white,
                                  ),
                                ),
                                const SizedBox(height: 4),
                                Text(
                                  prefs.telegramConnected
                                      ? 'Synced with @${prefs.telegramUsername ?? 'ThavireakBookmarkBot'}.'
                                      : 'Telegram not connected · Tap to link @ThavireakBookmarkBot.',
                                  style: TextStyle(
                                    fontSize: 12.5,
                                    height: 1.35,
                                    color: Colors.white.withValues(alpha: 0.9),
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(width: 12),
                          Container(
                            width: 48,
                            height: 48,
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.2),
                              borderRadius: BorderRadius.circular(14),
                            ),
                            child: const Icon(
                              Icons.send_rounded,
                              color: Colors.white,
                              size: 24,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 22),

              // General Settings group
              const Padding(
                padding: EdgeInsets.only(left: 4, bottom: 10),
                child: Text(
                  'General Settings',
                  style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                    color: kNearBlack,
                  ),
                ),
              ),
              _SettingsCard(
                child: Column(
                  children: [
                    _SettingsRow(
                      icon: Icons.workspace_premium_outlined,
                      label: 'Smart Bookmark Premium',
                      trailingText: '37% off',
                      onTap: () {
                        Navigator.of(context).push(
                          MaterialPageRoute<void>(
                            builder: (_) => PremiumOfferScreen(
                              store: widget.store,
                              openedFromSettings: true,
                            ),
                          ),
                        );
                      },
                    ),
                    const _SettingsDivider(),
                    _SettingsRow(
                      icon: Icons.notifications_none_rounded,
                      label: 'Notification Preferences',
                      trailingText:
                          prefs.preferredChannel == ReminderChannel.telegram
                              ? 'Telegram'
                              : 'Local',
                      onTap: _openReminderPrefsSheet,
                    ),
                    const _SettingsDivider(),
                    _SettingsRow(
                      icon: Icons.send_outlined,
                      label: 'Telegram Bot',
                      trailingText: prefs.telegramConnected
                          ? 'Connected'
                          : 'Off',
                      onTap: _openTelegramSheet,
                    ),
                    const _SettingsDivider(),
                    _SettingsRow(
                      icon: Icons.schedule_rounded,
                      label: 'Timezone',
                      trailingText: prefs.timezone,
                      onTap: () => _openPickerSheet(
                        title: 'Select Timezone',
                        options: _timezones,
                        selected: prefs.timezone,
                        onSelected: (tz) =>
                            widget.store.updatePreferences(timezone: tz),
                      ),
                    ),
                    const _SettingsDivider(),
                    _SettingsRow(
                      icon: Icons.devices_outlined,
                      label: 'Connected Account',
                      trailingText: prefs.accountUsername != null ? '1' : '0',
                      onTap: _openAccountSheet,
                    ),
                    const _SettingsDivider(),
                    _SettingsRow(
                      icon: Icons.language_rounded,
                      label: 'Language',
                      trailingText: _selectedLanguage,
                      onTap: () => _openPickerSheet(
                        title: 'Language',
                        options: _languages,
                        selected: _selectedLanguage,
                        onSelected: (lang) {
                          setState(() => _selectedLanguage = lang);
                          showAppSnackBar(context, 'Language set to $lang');
                        },
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 22),

              // Support & Others group
              const Padding(
                padding: EdgeInsets.only(left: 4, bottom: 10),
                child: Text(
                  'Support & Others',
                  style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                    color: kNearBlack,
                  ),
                ),
              ),
              _SettingsCard(
                child: Column(
                  children: [
                    _SettingsRow(
                      icon: Icons.help_outline_rounded,
                      label: 'Help Center',
                      onTap: () => _showInfoDialog(
                        'Help Center',
                        '• Tap any 3D pastel folder to open its links.\n'
                            '• Hold any subfolder or link card to select, share, pin, rename, move, or delete.\n'
                            '• Connect @ThavireakBookmarkBot to save and schedule links from Telegram.',
                      ),
                    ),
                    const _SettingsDivider(),
                    _SettingsRow(
                      icon: Icons.description_outlined,
                      label: 'Terms & Privacy',
                      onTap: () => _showInfoDialog(
                        'Terms & Privacy',
                        'Your bookmarks, folders, and local reminders stay stored privately on your device until you sign in. Telegram bot credentials remain strictly server-side.',
                      ),
                    ),
                    const _SettingsDivider(),
                    _SettingsRow(
                      icon: Icons.info_outline_rounded,
                      label: 'App Info',
                      trailingText: 'v1.0',
                      onTap: () => _showInfoDialog(
                        'Smart Bookmark',
                        'Version 1.0.0\n'
                            'Saved locally: ${widget.store.bookmarks.length} links · ${widget.store.folders.length} folders',
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),

              // Show "Log out" when signed in, or "Sign in / Sign up" when not signed in
              _SettingsCard(
                child: prefs.accountUsername != null
                    ? InkWell(
                        onTap: _confirmLogOut,
                        child: const Padding(
                          padding: EdgeInsets.symmetric(
                            horizontal: 16,
                            vertical: 15,
                          ),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Icon(
                                Icons.logout_rounded,
                                size: 20,
                                color: Color(0xFFB72E32),
                              ),
                              SizedBox(width: 8),
                              Text(
                                'Log out',
                                style: TextStyle(
                                  fontSize: 15.5,
                                  fontWeight: FontWeight.w700,
                                  color: Color(0xFFB72E32),
                                ),
                              ),
                            ],
                          ),
                        ),
                      )
                    : InkWell(
                        onTap: _openLoginPage,
                        child: const Padding(
                          padding: EdgeInsets.symmetric(
                            horizontal: 16,
                            vertical: 15,
                          ),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Icon(
                                Icons.login_rounded,
                                size: 20,
                                color: kNearBlack,
                              ),
                              SizedBox(width: 8),
                              Text(
                                'Sign in / Sign up',
                                style: TextStyle(
                                  fontSize: 15.5,
                                  fontWeight: FontWeight.w700,
                                  color: kNearBlack,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _SettingsCard extends StatelessWidget {
  const _SettingsCard({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.92),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: Colors.black.withValues(alpha: 0.05),
          width: 1,
        ),
        boxShadow: const [
          BoxShadow(
            color: Color(0x0E000000),
            blurRadius: 14,
            offset: Offset(0, 4),
          ),
        ],
      ),
      clipBehavior: Clip.antiAlias,
      child: child,
    );
  }
}

class _SettingsRow extends StatelessWidget {
  const _SettingsRow({
    required this.icon,
    required this.label,
    required this.onTap,
    this.trailingText,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final String? trailingText;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        child: Row(
          children: [
            Icon(icon, size: 21, color: kNearBlack),
            const SizedBox(width: 13),
            Expanded(
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.w500,
                  color: kNearBlack,
                ),
              ),
            ),
            if (trailingText != null) ...[
              const SizedBox(width: 8),
              Text(
                trailingText!,
                style: const TextStyle(
                  fontSize: 13.5,
                  color: kMutedInk,
                ),
              ),
            ],
            const SizedBox(width: 4),
            const Icon(
              Icons.chevron_right_rounded,
              size: 20,
              color: kMutedInk,
            ),
          ],
        ),
      ),
    );
  }
}

class _SettingsDivider extends StatelessWidget {
  const _SettingsDivider();

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(left: 50, right: 16),
      child: Container(
        height: 1,
        color: Colors.black.withValues(alpha: 0.06),
      ),
    );
  }
}
