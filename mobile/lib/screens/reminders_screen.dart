import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/ui_kit.dart';
import 'bookmark_detail_screen.dart';

class RemindersScreen extends StatefulWidget {
  const RemindersScreen({super.key, required this.store});

  final LibraryStore store;

  @override
  State<RemindersScreen> createState() => _RemindersScreenState();
}

class _RemindersScreenState extends State<RemindersScreen> {
  ReminderStatus _filter = ReminderStatus.upcoming;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.store,
      builder: (context, _) {
        final List<ReminderItem> items = widget.store.reminders
            .where((r) => r.status == _filter)
            .toList()
          ..sort((a, b) => a.remindAt.compareTo(b.remindAt));

        return ChildScreenScaffold(
          title: 'Remind me',
          subtitle: 'Schedule and manage bookmark reminders',
          trailing: InkWell(
            onTap: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => ReminderEditorScreen(store: widget.store),
                ),
              );
            },
            child: const Padding(
              padding: EdgeInsets.symmetric(vertical: 6, horizontal: 4),
              child: Text(
                'New reminder',
                style: TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w600,
                  color: kNearBlack,
                ),
              ),
            ),
          ),
          body: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
                child: Row(
                  children: [
                    for (int i = 0; i < ReminderStatus.values.length; i++) ...[
                      if (i > 0) const SizedBox(width: 20),
                      InkWell(
                        onTap: () => setState(
                          () => _filter = ReminderStatus.values[i],
                        ),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(vertical: 6),
                          child: Text(
                            ReminderStatus.values[i].label,
                            style: TextStyle(
                              fontSize: 15,
                              fontWeight: _filter == ReminderStatus.values[i]
                                  ? FontWeight.w700
                                  : FontWeight.w400,
                              color: kNearBlack,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              Expanded(
                child: items.isEmpty
                    ? Center(
                        child: Padding(
                          padding: const EdgeInsets.all(24),
                          child: Text(
                            'No ${_filter.label.toLowerCase()} reminders.',
                            style: const TextStyle(
                              fontSize: 14,
                              color: kMutedInk,
                            ),
                          ),
                        ),
                      )
                    : ListView.builder(
                        padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
                        itemCount: items.length,
                        itemBuilder: (context, index) {
                          final ReminderItem rem = items[index];
                          final BookmarkItem? bm =
                              widget.store.bookmarkById(rem.bookmarkId);
                          if (bm == null) return const SizedBox.shrink();
                          return Padding(
                            padding: const EdgeInsets.only(bottom: 12),
                            child: Container(
                              padding: const EdgeInsets.all(14),
                              decoration: BoxDecoration(
                                color: kWarmSurface,
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  InkWell(
                                    onTap: () {
                                      Navigator.of(context).push(
                                        MaterialPageRoute<void>(
                                          builder: (_) => BookmarkDetailScreen(
                                            store: widget.store,
                                            bookmarkId: bm.id,
                                          ),
                                        ),
                                      );
                                    },
                                    child: Text(
                                      bm.title,
                                      style: const TextStyle(
                                        fontSize: 15,
                                        fontWeight: FontWeight.w600,
                                        color: kNearBlack,
                                      ),
                                    ),
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    formatLocalDateTime(
                                      rem.remindAt,
                                      timezone:
                                          widget.store.preferences.timezone,
                                    ),
                                    style: const TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w500,
                                      color: kNearBlack,
                                    ),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    rem.deliverySummary,
                                    style: const TextStyle(
                                      fontSize: 12,
                                      color: kMutedInk,
                                    ),
                                  ),
                                  if (rem.status == ReminderStatus.upcoming) ...[
                                    const SizedBox(height: 10),
                                    Wrap(
                                      spacing: 8,
                                      runSpacing: 8,
                                      children: [
                                        AppActionButton(
                                          label: 'Reschedule',
                                          compact: true,
                                          onPressed: () {
                                            Navigator.of(context).push(
                                              MaterialPageRoute<void>(
                                                builder: (_) =>
                                                    ReminderEditorScreen(
                                                  store: widget.store,
                                                  initialBookmarkId: bm.id,
                                                ),
                                              ),
                                            );
                                          },
                                        ),
                                        AppActionButton(
                                          label: 'Mark done',
                                          compact: true,
                                          onPressed: () {
                                            widget.store.setReminderStatus(
                                              rem.id,
                                              ReminderStatus.completed,
                                            );
                                            showAppSnackBar(
                                              context,
                                              'Marked completed.',
                                            );
                                          },
                                        ),
                                        AppActionButton(
                                          label: 'Cancel',
                                          compact: true,
                                          onPressed: () {
                                            widget.store.setReminderStatus(
                                              rem.id,
                                              ReminderStatus.cancelled,
                                            );
                                            showAppSnackBar(
                                              context,
                                              'Reminder cancelled.',
                                            );
                                          },
                                        ),
                                      ],
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          );
                        },
                      ),
              ),
            ],
          ),
        );
      },
    );
  }
}

enum _ReminderPreset { laterToday, tomorrow, custom }

class ReminderEditorScreen extends StatefulWidget {
  const ReminderEditorScreen({
    super.key,
    required this.store,
    this.initialBookmarkId,
  });

  final LibraryStore store;
  final String? initialBookmarkId;

  @override
  State<ReminderEditorScreen> createState() => _ReminderEditorScreenState();
}

class _ReminderEditorScreenState extends State<ReminderEditorScreen> {
  String? _selectedBookmarkId;
  _ReminderPreset _preset = _ReminderPreset.tomorrow;
  late DateTime _resolvedTime;
  late ReminderChannel _channel;

  @override
  void initState() {
    super.initState();
    final List<BookmarkItem> all = widget.store.recentBookmarks;
    _selectedBookmarkId = widget.initialBookmarkId ??
        (all.isNotEmpty ? all.first.id : null);
    _channel = widget.store.preferences.preferredChannel;
    final ReminderItem? existing = _selectedBookmarkId != null
        ? widget.store.activeReminderFor(_selectedBookmarkId!)
        : null;
    if (existing != null) {
      _preset = _ReminderPreset.custom;
      _resolvedTime = existing.remindAt;
      _channel = existing.channel;
    } else {
      _resolvedTime = _computeTomorrow();
    }
  }

  DateTime _computeLaterToday() {
    final DateTime base = widget.store.now();
    final DateTime twoHours = base.add(const Duration(hours: 2));
    return DateTime(
      twoHours.year,
      twoHours.month,
      twoHours.day,
      twoHours.hour,
      twoHours.minute,
    );
  }

  DateTime _computeTomorrow() {
    final DateTime nextDay = widget.store.now().add(const Duration(days: 1));
    return DateTime(nextDay.year, nextDay.month, nextDay.day, 9, 0);
  }

  Future<void> _pickCustomDateTime() async {
    final DateTime now = widget.store.now();
    final DateTime? date = await showDatePicker(
      context: context,
      initialDate: _resolvedTime.isAfter(now) ? _resolvedTime : now,
      firstDate: now,
      lastDate: DateTime(now.year + 5),
    );
    if (date == null || !mounted) return;
    final TimeOfDay? time = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(_resolvedTime),
    );
    if (time == null || !mounted) return;
    setState(() {
      _preset = _ReminderPreset.custom;
      _resolvedTime = DateTime(
        date.year,
        date.month,
        date.day,
        time.hour,
        time.minute,
      );
    });
  }

  String _channelPreviewText() {
    if (_channel == ReminderChannel.telegram &&
        widget.store.preferences.telegramConnected) {
      return 'Telegram bot · accepted for delivery';
    }
    if (_channel == ReminderChannel.telegram) {
      return 'Local reminder · Telegram not connected';
    }
    return 'Local reminder · saved on device';
  }

  void _confirm() {
    final String? bmId = _selectedBookmarkId;
    if (bmId == null) {
      showAppSnackBar(context, 'Select a bookmark first.');
      return;
    }
    if (!_resolvedTime.isAfter(widget.store.now())) {
      showAppSnackBar(context, 'Choose a time in the future.');
      return;
    }
    final ReminderItem saved = widget.store.scheduleReminder(
      bookmarkId: bmId,
      remindAt: _resolvedTime,
      channel: _channel,
    );
    showAppSnackBar(
      context,
      'Reminder set for ${formatLocalDateTime(saved.remindAt)}.',
    );
    Navigator.of(context).pop(saved);
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.store,
      builder: (context, _) {
        final List<BookmarkItem> bookmarks = widget.store.recentBookmarks;
        final ReminderItem? existing = _selectedBookmarkId != null
            ? widget.store.activeReminderFor(_selectedBookmarkId!)
            : null;

        return ChildScreenScaffold(
          title: existing != null ? 'Edit reminder' : 'Set reminder',
          subtitle: 'Confirm exact local time and delivery channel',
          body: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (bookmarks.isEmpty)
                  const Text(
                    'Save a bookmark first to schedule a reminder.',
                    style: TextStyle(fontSize: 14, color: kMutedInk),
                  )
                else ...[
                  DropdownButtonFormField<String>(
                    initialValue: _selectedBookmarkId,
                    isExpanded: true,
                    decoration: appInputDecoration(
                      label: 'Bookmark',
                      hint: 'Choose bookmark',
                    ),
                    dropdownColor: kWarmBackground,
                    items: bookmarks
                        .map(
                          (b) => DropdownMenuItem<String>(
                            value: b.id,
                            child: Text(
                              b.title,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        )
                        .toList(),
                    onChanged: (val) {
                      setState(() => _selectedBookmarkId = val);
                    },
                  ),
                  const SizedBox(height: 18),
                  const Text(
                    'When',
                    style: TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                      color: kNearBlack,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      AppActionButton(
                        label: 'Later today',
                        primary: _preset == _ReminderPreset.laterToday,
                        compact: true,
                        onPressed: () {
                          setState(() {
                            _preset = _ReminderPreset.laterToday;
                            _resolvedTime = _computeLaterToday();
                          });
                        },
                      ),
                      AppActionButton(
                        label: 'Tomorrow',
                        primary: _preset == _ReminderPreset.tomorrow,
                        compact: true,
                        onPressed: () {
                          setState(() {
                            _preset = _ReminderPreset.tomorrow;
                            _resolvedTime = _computeTomorrow();
                          });
                        },
                      ),
                      AppActionButton(
                        label: 'Custom date & time',
                        primary: _preset == _ReminderPreset.custom,
                        compact: true,
                        onPressed: _pickCustomDateTime,
                      ),
                    ],
                  ),
                  const SizedBox(height: 18),
                  const Text(
                    'Delivery channel',
                    style: TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                      color: kNearBlack,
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
                          primary: _channel == ch,
                          compact: true,
                          onPressed: () => setState(() => _channel = ch),
                        ),
                    ],
                  ),
                  const SizedBox(height: 20),

                  // Resolved confirmation card
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: kWarmSurface,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: kNearBlack, width: 1.2),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Resolved schedule',
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                            color: kMutedInk,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          formatLocalDateTime(
                            _resolvedTime,
                            timezone: widget.store.preferences.timezone,
                          ),
                          style: const TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w600,
                            color: kNearBlack,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Channel: ${_channelPreviewText()}',
                          style: const TextStyle(
                            fontSize: 13,
                            color: kNearBlack,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 18),
                  AppActionButton(
                    label: 'Confirm reminder',
                    primary: true,
                    onPressed: _confirm,
                  ),
                  if (existing != null) ...[
                    const SizedBox(height: 10),
                    AppActionButton(
                      label: 'Cancel reminder',
                      destructive: true,
                      onPressed: () {
                        widget.store.cancelReminderForBookmark(
                          _selectedBookmarkId!,
                        );
                        showAppSnackBar(context, 'Reminder cancelled.');
                        Navigator.of(context).pop();
                      },
                    ),
                  ],
                ],
              ],
            ),
          ),
        );
      },
    );
  }
}
