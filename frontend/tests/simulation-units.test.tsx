// @vitest-environment jsdom
import { MantineProvider } from "@mantine/core";
import { fireEvent, render } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import {
  defaultMotion,
  defaultRules,
} from "../src/features/run-control/domain/settings";
import {
  MotionFields,
  RulesFields,
} from "../src/features/run-control/ui/settings-fields";

it("displays km and km/h and writes simulation settings in API units", () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
  const motionChanged = vi.fn();
  const rulesChanged = vi.fn();
  const { getByLabelText } = render(
    <MantineProvider env="test" forceColorScheme="light">
      <MotionFields value={defaultMotion} onChange={motionChanged} />
      <RulesFields value={defaultRules} onChange={rulesChanged} />
    </MantineProvider>,
  );

  const speed = getByLabelText<HTMLInputElement>("Максимальная скорость, км/ч");
  expect(speed.valueAsNumber).toBe(43.2);
  fireEvent.change(speed, { target: { value: "54" } });
  expect(motionChanged).toHaveBeenCalledWith({
    ...defaultMotion,
    max_speed_mps: 15,
  });

  const radius = getByLabelText<HTMLInputElement>("Радиус остановки, км");
  expect(radius.valueAsNumber).toBe(0.025);
  fireEvent.change(radius, { target: { value: "0.125" } });
  expect(rulesChanged).toHaveBeenCalledWith({
    ...defaultRules,
    stop_radius_m: 125,
  });
});
