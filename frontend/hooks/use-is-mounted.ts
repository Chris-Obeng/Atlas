"use client";

import { useSyncExternalStore } from "react";

/** Nothing to subscribe to — the value only changes on hydration. */
const subscribe = () => () => {};

/**
 * True only after hydration has completed in the browser.
 *
 * Use it for UI whose presence depends on something the server cannot know —
 * for example assistant-ui capability flags (`capabilities.voice`,
 * `capabilities.dictation`), which are derived from client-side runtime
 * adapters and are therefore false in the server HTML but true on the
 * client's first render. `useSyncExternalStore` returns the server snapshot
 * during hydration and the client snapshot afterwards, so the server tree and
 * the first client tree always agree and no hydration mismatch is reported.
 */
export const useIsMounted = () =>
  useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
