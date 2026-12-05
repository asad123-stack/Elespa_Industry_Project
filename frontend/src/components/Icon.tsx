import addCircle from "@material-symbols/svg-400/outlined/add_circle.svg?url";
import arrowBack from "@material-symbols/svg-400/outlined/arrow_back.svg?url";
import arrowForward from "@material-symbols/svg-400/outlined/arrow_forward.svg?url";
import arrowUpward from "@material-symbols/svg-400/outlined/arrow_upward.svg?url";
import batteryChargingFull from "@material-symbols/svg-400/outlined/battery_charging_full.svg?url";
import close from "@material-symbols/svg-400/outlined/close.svg?url";
import electricMoped from "@material-symbols/svg-400/outlined/electric_moped.svg?url";
import error from "@material-symbols/svg-400/outlined/error.svg?url";
import forum from "@material-symbols/svg-400/outlined/forum.svg?url";
import history from "@material-symbols/svg-400/outlined/history.svg?url";
import hourglassBottom from "@material-symbols/svg-400/outlined/hourglass_bottom.svg?url";
import inbox from "@material-symbols/svg-400/outlined/inbox.svg?url";
import inventory2 from "@material-symbols/svg-400/outlined/inventory_2.svg?url";
import keyboardArrowDown from "@material-symbols/svg-400/outlined/keyboard_arrow_down.svg?url";
import libraryBooks from "@material-symbols/svg-400/outlined/library_books.svg?url";
import memory from "@material-symbols/svg-400/outlined/memory.svg?url";
import menu from "@material-symbols/svg-400/outlined/menu.svg?url";
import monitoring from "@material-symbols/svg-400/outlined/monitoring.svg?url";
import playArrow from "@material-symbols/svg-400/outlined/play_arrow.svg?url";
import progressActivity from "@material-symbols/svg-400/outlined/progress_activity.svg?url";
import psychology from "@material-symbols/svg-400/outlined/psychology.svg?url";
import refresh from "@material-symbols/svg-400/outlined/refresh.svg?url";
import sensorsOff from "@material-symbols/svg-400/outlined/sensors_off.svg?url";
import settings from "@material-symbols/svg-400/outlined/settings.svg?url";
import settingsInputComponent from "@material-symbols/svg-400/outlined/settings_input_component.svg?url";
import smartToy from "@material-symbols/svg-400/outlined/smart_toy.svg?url";
import twoWheeler from "@material-symbols/svg-400/outlined/two_wheeler.svg?url";
import warning from "@material-symbols/svg-400/outlined/warning.svg?url";

const icons = {
  add_circle: addCircle,
  arrow_back: arrowBack,
  arrow_forward: arrowForward,
  arrow_upward: arrowUpward,
  battery_charging_full: batteryChargingFull,
  close,
  electric_moped: electricMoped,
  error,
  forum,
  history,
  hourglass_bottom: hourglassBottom,
  inbox,
  inventory_2: inventory2,
  keyboard_arrow_down: keyboardArrowDown,
  library_books: libraryBooks,
  memory,
  menu,
  monitoring,
  play_arrow: playArrow,
  progress_activity: progressActivity,
  psychology,
  refresh,
  sensors_off: sensorsOff,
  settings,
  settings_input_component: settingsInputComponent,
  smart_toy: smartToy,
  two_wheeler: twoWheeler,
  warning,
};

export type IconName = keyof typeof icons;

export function Icon({ name, className = "" }: { name: IconName; className?: string }) {
  const iconUrl = `url("${icons[name]}")`;
  return (
    <span
      aria-hidden="true"
      className={`icon ${className}`.trim()}
      style={{
        maskImage: iconUrl,
        WebkitMaskImage: iconUrl,
      }}
    />
  );
}
