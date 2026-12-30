{{flutter_js}}
{{flutter_build_config}}

// A dedicated host keeps Flutter from replacing the safe-area viewport.
_flutter.loader.load({
  config: { hostElement: document.getElementById('app') },
});
