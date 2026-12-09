import { useEffect, useId, useRef, useState } from 'react';

export default function MetricHelp({ title, children, guide, reading }) {
  const [open, setOpen] = useState(false);
  const [placement, setPlacement] = useState({ left: 0, above: false });
  const wrap = useRef(null);
  const id = useId();

  useEffect(() => {
    if (!open) return undefined;
    const dismissOutside = (event) => {
      if (!wrap.current?.contains(event.target)) setOpen(false);
    };
    const dismissEscape = (event) => {
      if (event.key === 'Escape') setOpen(false);
    };
    const dismissResize = () => setOpen(false);
    document.addEventListener('pointerdown', dismissOutside);
    document.addEventListener('keydown', dismissEscape);
    window.addEventListener('resize', dismissResize);
    return () => {
      document.removeEventListener('pointerdown', dismissOutside);
      document.removeEventListener('keydown', dismissEscape);
      window.removeEventListener('resize', dismissResize);
    };
  }, [open]);

  if (!children && !guide) return null;

  const toggle = () => {
    if (!open) {
      const { left: x, top, bottom } = wrap.current.getBoundingClientRect();
      const width = Math.min(260, window.innerWidth - 24);
      setPlacement({
        left: Math.max(12, Math.min(x, window.innerWidth - width - 12)) - x,
        above: window.innerHeight - bottom < 270 && top > window.innerHeight - bottom,
      });
    }
    setOpen(!open);
  };

  return (
    <span className="metric-help" ref={wrap}>
      <button
        type="button"
        className="metric-help-button"
        onClick={toggle}
        aria-label={`查看${title}的解释`}
        aria-expanded={open}
        aria-describedby={open ? id : undefined}
      >?</button>
      {open && (
        <span className="metric-help-popup" style={{ left: placement.left }} data-above={placement.above} id={id} role="tooltip">
          {reading?.text && (
            <span className="metric-help-current">
              <span className="metric-help-current-label">当前判断</span>
              <strong>{reading.text}{reading.detail && ` · ${reading.detail}`}</strong>
            </span>
          )}
          {guide ? (
            <>
              <span className="metric-help-description">{guide.description}</span>
              <span className="metric-help-rules">
                {guide.bands.map(({ range, conclusion }) => (
                  <span
                    className="metric-help-rule"
                    data-current={(reading?.band || reading?.text) === conclusion}
                    key={conclusion}
                  >
                    <span>{range}</span><strong>{conclusion}</strong>
                  </span>
                ))}
              </span>
            </>
          ) : children}
        </span>
      )}
    </span>
  );
}
