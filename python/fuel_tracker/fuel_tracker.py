import os
import sys
import ac
import acsys
import math
from third_party.sim_info import SimInfo

appName = "fuel_tracker"

# Scaling and color constants
MIN_SCALE = 0.6
MAX_SCALE = 2.5
SCALE_STEP = 0.1
BASE_WIDTH = 300.0
BASE_HEIGHT = 200.0
BASE_PADDING = 5.0

COLOR_WHITE = (1.0, 1.0, 1.0, 1.0)
COLOR_OVER_AVG = (1.0, 0.25, 0.25, 1.0)
COLOR_UNDER_AVG = (0.25, 0.95, 0.35, 1.0)
DELTA_EPSILON = 0.005

OPTIONS_FILE = os.path.join(os.path.dirname(__file__), "options.dat")

# Global variables
current_fuel = 0.0
last_fuel = 0.0
lap_fuel_usage = []  # Holds fuel used per lap
last_lap_count = 0
estimated_laps = 0
session_laps_remaining = 0
fuel_to_take = 0
true_avg = 0
target_fuel = 0
session = None

# Window size
window_scale = 1.0
window_width = BASE_WIDTH * window_scale
window_height = BASE_HEIGHT * window_scale
# dont add padding to height, otherwise it'll get used in box_size calculation
top_padding = 25
box_padding = BASE_PADDING * window_scale

# calculate box sizes needed with scaled padding
box_width = (window_width - (4.0 * box_padding)) / 3.0
box_height = (window_height - (4.0 * box_padding)) / 3.0

appWindow = None
btn_scale_down = None
btn_scale_up = None
grid_cells = []

# title labels
label_current_fuel_title = None
label_fuel_lap1_title = None
label_fuel_lap2_title = None
label_fuel_lap3_title = None
label_estimated_laps_title = None
label_session_laps_remaining_title = None
label_fuel_to_take_title = None
label_target_fuel_title = None
label_true_avg_title = None

label_current_fuel = None
label_fuel_lap1 = None
label_fuel_lap2 = None
label_fuel_lap3 = None
label_fuel_lap1_delta = None
label_fuel_lap2_delta = None
label_fuel_lap3_delta = None
label_estimated_laps = None
label_session_laps_remaining = None
label_fuel_to_take = None
label_target_fuel = None
label_true_avg = None


def log_to_file(msg):
    ac.log(appName + ": " + str(msg))


def log_to_console(msg):
    ac.console(appName + ": " + str(msg))


def log(msg):
    ac.log(appName + ": " + str(msg))
    ac.console(appName + ": " + str(msg))


def clamp_scale(scale):
    """Clamp UI scale factor to a safe supported range."""
    clamped = max(MIN_SCALE, min(MAX_SCALE, float(scale)))
    return round(clamped, 1)


def load_scale():
    """Load persisted UI scale factor if available, falling back to window_scale."""
    try:
        fh = open(OPTIONS_FILE, "r")
        raw = fh.readline().strip()
        fh.close()
        if raw:
            return clamp_scale(float(raw))
    except Exception:
        pass
    return clamp_scale(window_scale)


def save_scale(scale):
    """Persist the current UI scale factor next to the app script."""
    try:
        fh = open(OPTIONS_FILE, "w")
        fh.write("{:.1f}".format(scale))
        fh.close()
    except Exception:
        pass


def apply_scale(new_scale):
    """Recompute layout geometry and resize/reposition all controls for new_scale."""
    global \
        window_scale, \
        window_width, \
        window_height, \
        box_padding, \
        box_width, \
        box_height

    window_scale = clamp_scale(new_scale)
    window_width = BASE_WIDTH * window_scale
    window_height = BASE_HEIGHT * window_scale
    box_padding = BASE_PADDING * window_scale
    box_width = (window_width - (4.0 * box_padding)) / 3.0
    box_height = (window_height - (4.0 * box_padding)) / 3.0

    if appWindow is not None:
        ac.setSize(appWindow, window_width, window_height + top_padding)

    title_font = max(7, int(round(12.0 * window_scale)))
    value_font = max(8, int(round(13.0 * window_scale)))
    value_plain_font = max(8, int(round(14.0 * window_scale)))
    delta_font = max(7, int(round(10.0 * window_scale)))

    for title_lbl, value_lbl, delta_lbl, grid_x, grid_y in grid_cells:
        box_x = box_padding * (grid_x + 1) + (grid_x * box_width)
        box_y = box_padding * (grid_y + 1) + (grid_y * box_height) + top_padding

        ac.setSize(title_lbl, box_width, 20.0 * window_scale)
        ac.setPosition(title_lbl, box_x, box_y + 3.0 * window_scale)
        ac.setFontSize(title_lbl, title_font)

        if delta_lbl is not None:
            ac.setSize(value_lbl, box_width, 20.0 * window_scale)
            ac.setPosition(value_lbl, box_x, box_y + 21.0 * window_scale)
            ac.setFontSize(value_lbl, value_font)

            ac.setSize(delta_lbl, box_width, 16.0 * window_scale)
            ac.setPosition(delta_lbl, box_x, box_y + 40.0 * window_scale)
            ac.setFontSize(delta_lbl, delta_font)
        else:
            ac.setSize(value_lbl, box_width, 24.0 * window_scale)
            ac.setPosition(value_lbl, box_x, box_y + 26.0 * window_scale)
            ac.setFontSize(value_lbl, value_plain_font)

    btn_size = 18.0
    if btn_scale_down is not None:
        ac.setSize(btn_scale_down, btn_size, btn_size)
        ac.setPosition(btn_scale_down, window_width - (2.0 * btn_size + 8.0), 4.0)
        ac.setFontSize(btn_scale_down, 12)
    if btn_scale_up is not None:
        ac.setSize(btn_scale_up, btn_size, btn_size)
        ac.setPosition(btn_scale_up, window_width - (btn_size + 4.0), 4.0)
        ac.setFontSize(btn_scale_up, 12)


def on_scale_down(*args):
    apply_scale(window_scale - SCALE_STEP)
    save_scale(window_scale)


def on_scale_up(*args):
    apply_scale(window_scale + SCALE_STEP)
    save_scale(window_scale)


def create_centered_label(win, text):
    label = ac.addLabel(win, text)
    ac.setFontAlignment(label, "center")
    return label


def acMain(ac_version):
    global \
        appWindow, \
        btn_scale_down, \
        btn_scale_up, \
        grid_cells, \
        label_current_fuel, \
        label_fuel_lap1, \
        label_fuel_lap2, \
        label_fuel_lap3, \
        label_fuel_lap1_delta, \
        label_fuel_lap2_delta, \
        label_fuel_lap3_delta, \
        label_estimated_laps, \
        label_session_laps_remaining, \
        label_fuel_to_take, \
        label_target_fuel, \
        label_true_avg, \
        label_current_fuel_title, \
        label_fuel_lap1_title, \
        label_fuel_lap2_title, \
        label_fuel_lap3_title, \
        label_estimated_laps_title, \
        label_session_laps_remaining_title, \
        label_fuel_to_take_title, \
        label_target_fuel_title, \
        label_true_avg_title

    # Create app window
    appWindow = ac.newApp(appName)
    log("Fuel Tracker Initialized")

    # Scale controls in top-right header
    btn_scale_down = ac.addButton(appWindow, "-")
    ac.addOnClickedListener(btn_scale_down, on_scale_down)
    btn_scale_up = ac.addButton(appWindow, "+")
    ac.addOnClickedListener(btn_scale_up, on_scale_up)

    # Create title labels
    label_current_fuel_title = create_centered_label(appWindow, "Current Fuel")
    label_fuel_lap1_title = create_centered_label(appWindow, "Lap 1")
    label_fuel_lap2_title = create_centered_label(appWindow, "Lap 2")
    label_fuel_lap3_title = create_centered_label(appWindow, "Lap 3")
    label_estimated_laps_title = create_centered_label(appWindow, "Fuel Rem")
    label_session_laps_remaining_title = create_centered_label(appWindow, "Sesh Rem")
    label_fuel_to_take_title = create_centered_label(appWindow, "Refuel")
    label_target_fuel_title = create_centered_label(appWindow, "Target")
    label_true_avg_title = create_centered_label(appWindow, "True Avg")

    # Create value and delta labels
    label_current_fuel = create_centered_label(appWindow, "0.00 L")
    label_fuel_lap1 = create_centered_label(appWindow, "--")
    label_fuel_lap2 = create_centered_label(appWindow, "--")
    label_fuel_lap3 = create_centered_label(appWindow, "--")
    label_fuel_lap1_delta = create_centered_label(appWindow, "")
    label_fuel_lap2_delta = create_centered_label(appWindow, "")
    label_fuel_lap3_delta = create_centered_label(appWindow, "")
    label_estimated_laps = create_centered_label(appWindow, "0.00 laps")
    label_session_laps_remaining = create_centered_label(appWindow, "0.00 laps")
    label_fuel_to_take = create_centered_label(appWindow, "0.00 L")
    label_true_avg = create_centered_label(appWindow, "0.00 L")
    label_target_fuel = create_centered_label(appWindow, "0.00 L")

    grid_cells = [
        (label_fuel_lap1_title, label_fuel_lap1, label_fuel_lap1_delta, 0, 0),
        (label_fuel_lap2_title, label_fuel_lap2, label_fuel_lap2_delta, 0, 1),
        (label_fuel_lap3_title, label_fuel_lap3, label_fuel_lap3_delta, 0, 2),
        (label_current_fuel_title, label_current_fuel, None, 1, 0),
        (label_target_fuel_title, label_target_fuel, None, 1, 1),
        (label_true_avg_title, label_true_avg, None, 1, 2),
        (label_estimated_laps_title, label_estimated_laps, None, 2, 0),
        (label_session_laps_remaining_title, label_session_laps_remaining, None, 2, 1),
        (label_fuel_to_take_title, label_fuel_to_take, None, 2, 2),
    ]

    apply_scale(load_scale())

    # Set up render callback
    ac.addRenderCallback(appWindow, onFormRender)

    return appName


def check_session_change(siminfo):
    global session
    newsession = siminfo.graphics.session
    if session is None:
        session = newsession
        return False
    if session != newsession:
        log(session)
        log(newsession)
        session = newsession
        log("Resetting for new session.")
        return True

    return False


def reset_all():
    global \
        current_fuel, \
        last_fuel, \
        lap_fuel_usage, \
        last_lap_count, \
        estimated_laps, \
        session_laps_remaining, \
        fuel_to_take, \
        true_avg, \
        target_fuel, \
        session

    current_fuel = 0.0
    last_fuel = 0.0
    lap_fuel_usage = []  # Holds fuel used per lap
    last_lap_count = 0
    estimated_laps = 0
    session_laps_remaining = 0
    fuel_to_take = 0
    true_avg = 0
    target_fuel = 0
    session = None


def acUpdate(deltaT):
    global \
        current_fuel, \
        last_fuel, \
        lap_fuel_usage, \
        last_lap_count, \
        estimated_laps, \
        session_laps_remaining, \
        fuel_to_take, \
        true_avg, \
        target_fuel

    siminfo = SimInfo()

    # check if session has changed
    if check_session_change(siminfo):
        reset_all()

    lap_invalid = False
    # session info
    session = siminfo.graphics.session
    # Get the current lap count
    current_lap_count = ac.getCarState(0, acsys.CS.LapCount)
    # Get the current fuel level
    current_fuel = float(siminfo.physics.fuel)
    # speed
    speed = ac.getCarState(0, acsys.CS.SpeedKMH)

    # if we are in our pit box, reset everything
    # need to reset fuel usage, for back to pits usage
    # ignore during race sessions
    if ac.isCarInPit(0):
        lap_invalid = True
        last_fuel = 0
        last_lap_count = current_lap_count

    # start edge case, use 10kph as we have started moving
    # this speed check should fix issue with last_fuel starting at 30L
    if last_fuel == 0.0 and current_fuel != 0.0 and speed > 10:
        last_fuel = current_fuel

    if last_fuel < 0:
        lap_invalid = True
        last_fuel = 0
        last_lap_count = current_lap_count

    should_recalculate_fuel_to_take = False

    # Check if the lap count has updated (new lap)
    if current_lap_count != last_lap_count:
        # Calculate fuel used on the last lap
        fuel_used_last_lap = last_fuel - current_fuel

        # Update the lap fuel usage
        if not lap_invalid:
            lap_fuel_usage.append(fuel_used_last_lap)

        # Update last lap count
        last_lap_count = current_lap_count

        # Update last fuel level for the next lap
        last_fuel = current_fuel

        # Estimate laps remaining if time based
        # TODO: Implement non-timed race
        # is_timed_race = int(siminfo.static.isTimedRace)
        # has_extra_lap = int(siminfo.static.hasExtraLap)
        # Get remaining session time
        try:
            session_time_remaining_ms = float(siminfo.graphics.sessionTimeLeft)
            # Utilize best time for estimate
            best_lap_time = str(siminfo.graphics.bestTime)
            best_lap_time_ms = lap_time_to_ms(best_lap_time)
            if best_lap_time_ms != 0:
                session_laps_remaining = math.ceil(
                    session_time_remaining_ms / best_lap_time_ms
                )
                # recalculate fuel neeeded
                should_recalculate_fuel_to_take = True

        except:
            session_laps_remaining = 0

    # do a simple ignore erraneous records to best estimate fuel_usage
    try:
        mean = sum(lap_fuel_usage) / len(lap_fuel_usage)
        squared_diffs = [(x - mean) ** 2 for x in lap_fuel_usage]
        variance = sum(squared_diffs) / len(lap_fuel_usage)
        std_dev = math.sqrt(variance)

        true_avg = 0
        true_avg_count = 0
        for fuel in lap_fuel_usage:
            # Include boundary values so 1-2 lap or constant-usage samples still produce an average
            if fuel <= (mean + std_dev) and fuel >= (mean - std_dev):
                true_avg += fuel
                true_avg_count += 1

        if true_avg_count > 0:
            true_avg /= true_avg_count

        if true_avg > 0:
            estimated_laps = current_fuel / true_avg
            # recalculate fuel needed
            if should_recalculate_fuel_to_take:
                fuel_to_take = session_laps_remaining * true_avg - current_fuel
                target_fuel = current_fuel / session_laps_remaining
    except:
        estimated_laps = 0

    siminfo.close()


def format_lap_vs_avg(lap_fuel, avg_fuel):
    """Return (value_text, delta_text, color_rgba) comparing a lap to average."""
    value_text = "{:.2f} L".format(lap_fuel)
    if avg_fuel <= 0.0:
        return value_text, "", COLOR_WHITE

    delta = lap_fuel - avg_fuel
    if delta >= DELTA_EPSILON:
        return value_text, "{:+.2f} L".format(delta), COLOR_OVER_AVG
    if delta <= -DELTA_EPSILON:
        return value_text, "{:+.2f} L".format(delta), COLOR_UNDER_AVG
    return value_text, "0.00 L", COLOR_WHITE


def update_lap_cell(value_label, delta_label, index_from_end):
    """Update a lap fuel cell's text, delta from average, and over/under color."""
    if len(lap_fuel_usage) >= index_from_end:
        lap_fuel = lap_fuel_usage[-index_from_end]
        value_text, delta_text, color = format_lap_vs_avg(lap_fuel, true_avg)
    else:
        value_text, delta_text, color = "--", "", COLOR_WHITE

    ac.setText(value_label, value_text)
    ac.setFontColor(value_label, *color)
    ac.setText(delta_label, delta_text)
    ac.setFontColor(delta_label, *color)


def draw_box(x, y, width, height):
    """
    Draws a box using the draw() function with the given x, y coordinates,
    width, and height.
    """
    ac.glColor3f(0, 1, 0)
    ac.glQuad(x, y + top_padding, width, 1)  # Top edge
    ac.glQuad(x, y + top_padding + height - 1, width, 1)  # Bottom edge
    ac.glQuad(x, y + top_padding, 1, height)  # Left edge
    ac.glQuad(x + width - 1, y + top_padding, 1, height)  # Right edge
    ac.glColor3f(0, 0, 1)


def onFormRender(deltaT):
    global \
        current_fuel, \
        lap_fuel_usage, \
        label_current_fuel, \
        label_fuel_lap1, \
        label_fuel_lap2, \
        label_fuel_lap3, \
        label_fuel_lap1_delta, \
        label_fuel_lap2_delta, \
        label_fuel_lap3_delta, \
        label_session_laps_remaining, \
        label_fuel_to_take, \
        label_true_avg, \
        label_target_fuel

    # draw scaled 3x3 boxes within window
    for grid_x in range(3):
        for grid_y in range(3):
            box_x = box_padding * (grid_x + 1) + (grid_x * box_width)
            box_y = box_padding * (grid_y + 1) + (grid_y * box_height)
            draw_box(box_x, box_y, box_width, box_height)

    # Update the labels with current fuel level, last 3 laps (+ delta/color), and race estimates
    ac.setText(label_current_fuel, "{:.2f} L".format(current_fuel))
    update_lap_cell(label_fuel_lap1, label_fuel_lap1_delta, 1)
    update_lap_cell(label_fuel_lap2, label_fuel_lap2_delta, 2)
    update_lap_cell(label_fuel_lap3, label_fuel_lap3_delta, 3)
    ac.setText(label_estimated_laps, "{:.2f} laps".format(estimated_laps))
    ac.setText(
        label_session_laps_remaining,
        "{:.2f} laps".format(session_laps_remaining),
    )
    ac.setText(label_fuel_to_take, "{:.2f} L".format(fuel_to_take))
    ac.setText(label_target_fuel, "{:.2f} L".format(target_fuel))
    ac.setText(label_true_avg, "{:.2f} L".format(true_avg))


def lap_time_to_ms(time_str: str) -> float:
    # Handle missing or invalid format
    if not time_str or "-" in time_str:
        return 0.0

    try:
        minutes, seconds, millis = time_str.split(":")
        total_ms = (int(minutes) * 60 * 1000) + (int(seconds) * 1000) + int(millis)
        return float(total_ms)
    except ValueError:
        return 0.0
