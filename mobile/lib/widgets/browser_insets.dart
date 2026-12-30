import 'dart:js_interop';

import 'package:flutter/widgets.dart';

@JS('observeSafeArea')
external void _observeSafeArea(JSFunction update);

// A single observer lives for the lifetime of the web app.
final browserInsets = _watchInsets();

ValueNotifier<EdgeInsets> _watchInsets() {
  final insets = ValueNotifier(EdgeInsets.zero);
  _observeSafeArea(
    (double left, double top, double right, double bottom) {
      insets.value = EdgeInsets.fromLTRB(left, top, right, bottom);
    }.toJS,
  );
  return insets;
}
