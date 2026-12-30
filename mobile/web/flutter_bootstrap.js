{{flutter_js}}
{{flutter_build_config}}

window.observeSafeArea = (update) => {
  const probe = document.getElementById('safe-area');
  const measure = () => {
    const style = getComputedStyle(probe);
    update(parseFloat(style.paddingLeft), parseFloat(style.paddingTop),
           parseFloat(style.paddingRight), parseFloat(style.paddingBottom));
  };
  measure();
  new ResizeObserver(measure).observe(probe, { box: 'border-box' });
};

// A dedicated host keeps Flutter from replacing the safe-area viewport.
_flutter.loader.load({
  config: { hostElement: document.getElementById('app') },
});
