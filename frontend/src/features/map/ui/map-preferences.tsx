import { Menu, UnstyledButton, useMantineColorScheme } from "@mantine/core";
import type { Basemap } from "../model/basemaps";
import {
  check,
  chevronDark,
  chevronLight,
  layersDark,
  layersLight,
  moon,
  scheme,
  streets,
  sun,
} from "./assets";
import classes from "./map-preferences.module.css";

const choices = [
  {
    id: "streets",
    label: "Улицы",
    description: "Дороги, кварталы и ориентиры",
    image: streets,
  },
  {
    id: "scheme",
    label: "Схема",
    description: "Основные дороги и районы",
    image: scheme,
  },
] as const;

export function MapPreferences({
  value,
  onChange,
  dark,
}: {
  value: Basemap;
  onChange: (value: Basemap) => void;
  dark: boolean;
}) {
  const { setColorScheme } = useMantineColorScheme();
  return (
    <div className={classes.MapPreferences} role="group" aria-label="Вид карты">
      <Menu
        position="bottom-end"
        offset={{ mainAxis: 8, crossAxis: 104 }}
        width={272}
        shadow="md"
        radius={12}
      >
        <Menu.Target>
          <UnstyledButton className={classes.Control}>
            <img src={dark ? layersDark : layersLight} alt="" />
            Слои
            <img src={dark ? chevronDark : chevronLight} alt="" />
          </UnstyledButton>
        </Menu.Target>
        <Menu.Dropdown className={classes.Menu} aria-label="Слои карты">
          <Menu.Label className={classes.Heading}>Слои карты</Menu.Label>
          <Menu.RadioGroup value={value}>
            {choices.map((choice) => (
              <Menu.RadioItem
                key={choice.id}
                value={choice.id}
                onChange={() => onChange(choice.id)}
                closeMenuOnClick
                className={classes.Option}
                classNames={{ itemIndicator: classes.Indicator }}
                checkIcon={<img src={check} alt="" />}
              >
                <span className={classes.Preview}>
                  <img src={choice.image} alt="" />
                  <span>
                    <strong>{choice.label}</strong>
                    <small>{choice.description}</small>
                  </span>
                </span>
              </Menu.RadioItem>
            ))}
          </Menu.RadioGroup>
          <Menu.Divider />
          <Menu.Label className={classes.Credits}>
            <a href="https://openfreemap.org/">OpenFreeMap</a>
            {" · "}
            <a href="https://openmaptiles.org/">© OpenMapTiles</a>
            {" · "}
            <a href="https://www.openstreetmap.org/copyright">
              © OpenStreetMap
            </a>
          </Menu.Label>
        </Menu.Dropdown>
      </Menu>
      <UnstyledButton
        className={classes.Control}
        aria-label="Тёмная тема"
        aria-pressed={dark}
        onClick={() => setColorScheme(dark ? "light" : "dark")}
      >
        <img src={dark ? moon : sun} alt="" />
        <span className={classes.ThemeLabel}>
          {dark ? "Тёмная" : "Светлая"}
        </span>
      </UnstyledButton>
    </div>
  );
}
