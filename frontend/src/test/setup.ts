import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

// findBy* waits up to 1 s by default: too little for a busy CI runner.
configure({ asyncUtilTimeout: 3_000 });

afterEach(() => {
  cleanup();
});
