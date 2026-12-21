/** A move longer than this before the delay is a scroll or a swipe, not a press. */
const MOVE_TOLERANCE_PX = 10;

/** Held on the pressed element so the phone shows no callout and selects no text. */
const PRESS_STYLES = ["-webkit-touch-callout", "-webkit-user-select", "user-select"];

/** A click that ends a fired press comes within a frame or two of the release. */
const CLICK_GUARD_MS = 600;

const CAPTURE = { capture: true };

/**
 * Returns a `pointerdown` handler that calls `onLongPress(down)` once a touch or pen press
 * on the handler's element is held for `delay` ms; `down.target` is what was pressed. A mouse is ignored: it has right-click.
 * A move past 10 px, a scroll, a second finger or an early release cancels the press, and
 * the click that ends a fired press is swallowed, so a link or an image under it stays shut.
 *
 * A trimmed copy of frappe-ui's `useLongPress` (frappe/frappe-ui#1423), which hosts on an
 * older frappe-ui do not have.
 */
export function longPressHandler(
  onLongPress: (down: PointerEvent) => void,
  delay = 400
): (event: PointerEvent) => void {
  let endPress: (() => void) | undefined;

  return function start(down: PointerEvent) {
    endPress?.();
    if (down.pointerType === "mouse" || !down.isPrimary) return;
    const element = down.currentTarget as HTMLElement;
    const restoreStyles = holdStyles(element);
    const timer = setTimeout(() => {
      swallowNextClick();
      onLongPress(down);
    }, delay);

    const move = (event: PointerEvent) => {
      const distance = Math.hypot(event.clientX - down.clientX, event.clientY - down.clientY);
      if (event.pointerId === down.pointerId && distance > MOVE_TOLERANCE_PX) end();
    };
    const listeners: [string, EventListener][] = [
      ["pointermove", move as EventListener],
      ["pointerup", () => end()],
      ["pointercancel", () => end()],
      ["scroll", () => end()],
    ];
    function end() {
      clearTimeout(timer);
      restoreStyles();
      for (const [type, listener] of listeners) window.removeEventListener(type, listener, CAPTURE);
      endPress = undefined;
    }
    for (const [type, listener] of listeners) window.addEventListener(type, listener, CAPTURE);
    endPress = end;
  };
}

function holdStyles(element: HTMLElement): () => void {
  const saved = PRESS_STYLES.map((name) => [name, element.style.getPropertyValue(name)]);
  for (const name of PRESS_STYLES) element.style.setProperty(name, "none");
  return () => {
    for (const [name, value] of saved) {
      if (value) element.style.setProperty(name, value);
      else element.style.removeProperty(name);
    }
  };
}

/** Most browsers send no click after a long touch, so the guard also lapses on its own. */
function swallowNextClick() {
  const swallow = (event: Event) => {
    event.preventDefault();
    event.stopPropagation();
    remove();
  };
  const remove = () => window.removeEventListener("click", swallow, CAPTURE);
  window.addEventListener("click", swallow, CAPTURE);
  setTimeout(remove, CLICK_GUARD_MS);
}
