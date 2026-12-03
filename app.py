from __future__ import annotations

import queue
import re
import threading
import tkinter.font as tkfont

import customtkinter as ctk
import tkintermapview
from PIL import Image, ImageDraw, ImageFont, ImageTk

APP_TITLE = "PA Healthcare Finder"
WINDOW_SIZE = (1280, 800)
MIN_SIZE = (980, 620)
SIDEBAR_WIDTH = 380
RESULT_LIMIT = 5

WHITE = "#FFFFFF"
INK = "#111418"
MUTED = "#5F6672"
SUBTLE = "#F3F4F6"
SUBTLE_HOVER = "#E8EAED"
BORDER = "#ECEEF1"
ACCENT = "#2563EB"
ACCENT_HOVER = "#1D4ED8"
SELECTED = "#EFF4FF"
ROW_HOVER = "#F7F8FA"

FONT_FAMILY = "Segoe UI"
PA_CENTER = (40.95, -77.65)
PA_ZOOM = 7
PA_BOUNDS = (39.72, 42.27, -80.52, -74.69)
TABS = {"All": None, "Hospital": "hospital", "Clinic": "clinic", "Doctor": "doctor"}
METERS_PER_MILE = 1609.344
FEET_PER_METER = 3.28084
COORDINATE_PATTERN = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")
TILE_SERVER = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"


def format_distance(meters: float) -> str:
    miles = meters / METERS_PER_MILE
    if miles < 0.1:
        return f"{max(50, round(meters * FEET_PER_METER / 50) * 50)} ft"
    return f"{miles:.1f} mi"


def format_duration(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60} min"


def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    for name in (("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def draw_icon(kind: str, color: str, size: int = 64) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    s = size / 24
    width = max(2, round(2 * s))

    def line(points):
        draw.line([(x * s, y * s) for x, y in points], fill=color, width=width, joint="curve")
        for x, y in (points[0], points[-1]):
            r = width / 2
            draw.ellipse((x * s - r, y * s - r, x * s + r, y * s + r), fill=color)

    if kind == "search":
        draw.ellipse((4 * s, 4 * s, 18 * s, 18 * s), outline=color, width=width)
        line([(16.2, 16.2), (20, 20)])
    elif kind == "clear":
        line([(6, 6), (18, 18)])
        line([(18, 6), (6, 18)])
    elif kind in ("depart", "straight"):
        line([(12, 20), (12, 4)])
        line([(6, 10), (12, 4), (18, 10)])
    elif kind in ("right", "left"):
        points = [(7, 20), (7, 13), (8, 10.5), (10.5, 9), (18, 9)]
        head = [(14, 5), (18, 9), (14, 13)]
        if kind == "left":
            points = [(24 - x, y) for x, y in points]
            head = [(24 - x, y) for x, y in head]
        line(points)
        line(head)
    elif kind in ("slight_right", "slight_left"):
        points = [(9, 20), (9, 14), (17, 6)]
        head = [(11, 6), (17, 6), (17, 12)]
        if kind == "slight_left":
            points = [(24 - x, y) for x, y in points]
            head = [(24 - x, y) for x, y in head]
        line(points)
        line(head)
    elif kind == "uturn":
        line([(8, 20), (8, 9), (9.5, 5.5), (12, 4.5), (14.5, 5.5), (16, 9), (16, 15)])
        line([(12, 12), (16, 16), (20, 12)])
    else:
        draw.ellipse((5 * s, 3 * s, 19 * s, 17 * s), outline=color, width=width)
        draw.polygon([(7 * s, 13 * s), (12 * s, 22 * s), (17 * s, 13 * s)], fill=color)
        draw.ellipse((6.5 * s, 4.5 * s, 17.5 * s, 15.5 * s), fill=(0, 0, 0, 0))
        draw.ellipse((5 * s, 3 * s, 19 * s, 17 * s), outline=color, width=width)
        draw.ellipse((9.5 * s, 7.5 * s, 14.5 * s, 12.5 * s), fill=color)
    return image


def draw_pin(text: str, selected: bool, scale: float) -> ImageTk.PhotoImage:
    diameter = round((34 if selected else 28) * scale)
    factor = 4
    big = diameter * factor
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    border = round(2 * scale * factor)
    fill, outline, text_color = (ACCENT, WHITE, WHITE) if selected else (WHITE, INK, INK)
    draw.ellipse((0, 0, big - 1, big - 1), fill=outline)
    draw.ellipse((border, border, big - 1 - border, big - 1 - border), fill=fill)
    font = load_font(round((15 if selected else 13) * scale * factor), bold=True)
    draw.text((big / 2, big / 2), text, fill=text_color, font=font, anchor="mm")
    return ImageTk.PhotoImage(image.resize((diameter, diameter), Image.LANCZOS))


def draw_origin(scale: float) -> ImageTk.PhotoImage:
    diameter = round(44 * scale)
    factor = 4
    big = diameter * factor
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((0, 0, big - 1, big - 1), fill=(37, 99, 235, 44))
    dot = round(20 * scale * factor)
    ring = round(3 * scale * factor)
    lo, hi = (big - dot) / 2, (big + dot) / 2
    draw.ellipse((lo, lo, hi, hi), fill=WHITE)
    draw.ellipse((lo + ring, lo + ring, hi - ring, hi - ring), fill=ACCENT)
    return ImageTk.PhotoImage(image.resize((diameter, diameter), Image.LANCZOS))


class ResultRow(ctk.CTkFrame):
    def __init__(self, master, app: "HealthcareFinderApp", rank: int, result: dict, selected: bool):
        super().__init__(master, corner_radius=12, fg_color=SELECTED if selected else WHITE)
        self.app = app
        self.rank = rank
        self.selected = selected
        self.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            self, text=str(rank + 1), width=26, height=26, corner_radius=13,
            fg_color=ACCENT if selected else SUBTLE, text_color=WHITE if selected else INK,
            font=app.font(13, "bold")
        ).grid(row=0, column=0, rowspan=2, padx=(12, 12), pady=12)

        ctk.CTkLabel(
            self, text=app.ellipsize(result["name"], 200, app.font(15, "bold")), anchor="w",
            text_color=INK, font=app.font(15, "bold"), height=20
        ).grid(row=0, column=1, sticky="sw", pady=(12, 0))
        ctk.CTkLabel(
            self, text=result["category"].title(), anchor="w", text_color=MUTED, font=app.font(13), height=18
        ).grid(row=1, column=1, sticky="nw", pady=(0, 12))
        ctk.CTkLabel(
            self, text=format_distance(result["distance"]), anchor="e", text_color=INK,
            font=app.font(15, "bold"), height=20
        ).grid(row=0, column=2, sticky="se", padx=12, pady=(12, 0))
        ctk.CTkLabel(
            self, text=format_duration(result["duration"]), anchor="e", text_color=MUTED,
            font=app.font(13), height=18
        ).grid(row=1, column=2, sticky="ne", padx=12, pady=(0, 12))

        if selected:
            steps = ctk.CTkFrame(self, fg_color="transparent")
            steps.grid(row=2, column=0, columnspan=3, sticky="ew", padx=(50, 12), pady=(0, 12))
            steps.grid_columnconfigure(1, weight=1)
            for index, step in enumerate(result["steps"]):
                ctk.CTkLabel(steps, text="", image=app.step_icon(step["maneuver"]), width=16).grid(
                    row=index, column=0, sticky="n", pady=(3, 5), padx=(0, 10))
                ctk.CTkLabel(
                    steps, text=step["instruction"], anchor="w", justify="left", wraplength=190,
                    text_color=INK, font=app.font(14)
                ).grid(row=index, column=1, sticky="w", pady=(0, 5))
                ctk.CTkLabel(
                    steps, text=format_distance(step["distance"]) if step["distance"] else "", anchor="e",
                    text_color=MUTED, font=app.font(13)
                ).grid(row=index, column=2, sticky="ne", padx=(8, 0), pady=(0, 5))

        self.bind_tree(self)

    def bind_tree(self, widget):
        widget.bind("<Button-1>", lambda _: self.app.select_result(self.rank), add="+")
        widget.bind("<Enter>", lambda _: self.hover(True), add="+")
        widget.bind("<Leave>", lambda _: self.hover(False), add="+")
        widget.configure(cursor="hand2")
        for child in widget.winfo_children():
            self.bind_tree(child)

    def hover(self, inside: bool):
        if not self.selected:
            self.configure(fg_color=ROW_HOVER if inside else WHITE)


class MatchRow(ctk.CTkFrame):
    def __init__(self, master, app: "HealthcareFinderApp", match: tuple[str, tuple[float, float]]):
        super().__init__(master, corner_radius=8, fg_color=WHITE)
        address, (latitude, longitude) = match
        title, _, rest = address.partition(", ")
        ctk.CTkLabel(self, text=title, anchor="w", text_color=INK, font=app.font(14, "bold"), height=18).pack(
            fill="x", padx=12, pady=(8, 0))
        ctk.CTkLabel(
            self, text=app.ellipsize(rest, 320, app.font(13)), anchor="w", text_color=MUTED,
            font=app.font(13), height=18
        ).pack(fill="x", padx=12, pady=(0, 8))
        self.command = lambda: app.choose_origin(title, latitude, longitude)
        self.bind_tree(self)

    def bind_tree(self, widget):
        widget.bind("<Button-1>", lambda _: self.command(), add="+")
        widget.bind("<Enter>", lambda _: self.configure(fg_color=SUBTLE), add="+")
        widget.bind("<Leave>", lambda _: self.configure(fg_color=WHITE), add="+")
        widget.configure(cursor="hand2")
        for child in widget.winfo_children():
            self.bind_tree(child)


class HealthcareFinderApp(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("light")
        super().__init__(fg_color=WHITE)
        self.title(APP_TITLE)
        self.geometry(f"{WINDOW_SIZE[0]}x{WINDOW_SIZE[1]}")
        self.minsize(*MIN_SIZE)

        self.graph = None
        self.facilities = None
        self.find_nearest_facilities = None
        self.location_search = None
        self.origin = None
        self.results = []
        self.selected = 0
        self.request_id = 0
        self.markers = []
        self.paths = []
        self.origin_marker = None
        self.result_rows = []
        self.tasks = queue.Queue()
        self.fonts = {}
        self.icons = {}

        self.build_loading_view()
        self.after(50, self.poll_tasks)
        self.run_in_background(self.load_backend, self.on_backend_loaded, self.on_backend_failed)

    def font(self, size: int, weight: str = "normal") -> ctk.CTkFont:
        key = (size, weight)
        if key not in self.fonts:
            self.fonts[key] = ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)
        return self.fonts[key]

    def ellipsize(self, text: str, max_width: int, font: ctk.CTkFont) -> str:
        measure = tkfont.Font(family=FONT_FAMILY, size=-font.cget("size"), weight=font.cget("weight"))
        if measure.measure(text) <= max_width:
            return text
        while text and measure.measure(text + "…") > max_width:
            text = text[:-1]
        return text.rstrip() + "…"

    def step_icon(self, maneuver: str) -> ctk.CTkImage:
        if maneuver not in self.icons:
            image = draw_icon(maneuver, ACCENT)
            self.icons[maneuver] = ctk.CTkImage(light_image=image, size=(16, 16))
        return self.icons[maneuver]

    def ui_icon(self, kind: str, size: int) -> ctk.CTkImage:
        key = f"ui:{kind}:{size}"
        if key not in self.icons:
            self.icons[key] = ctk.CTkImage(light_image=draw_icon(kind, MUTED), size=(size, size))
        return self.icons[key]

    def scale(self) -> float:
        return ctk.ScalingTracker.get_window_scaling(self)

    def run_in_background(self, task, on_done, on_error, request_id=None):
        def worker():
            try:
                result = task()
            except Exception as error:
                self.tasks.put((on_error, error, request_id))
            else:
                self.tasks.put((on_done, result, request_id))

        threading.Thread(target=worker, daemon=True).start()

    def poll_tasks(self):
        try:
            while True:
                callback, value, request_id = self.tasks.get_nowait()
                if request_id is None or request_id == self.request_id:
                    callback(value)
        except queue.Empty:
            pass
        self.after(50, self.poll_tasks)

    def build_loading_view(self):
        self.loading_view = ctk.CTkFrame(self, fg_color=WHITE)
        self.loading_view.pack(fill="both", expand=True)
        center = ctk.CTkFrame(self.loading_view, fg_color=WHITE)
        center.place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(center, text=APP_TITLE, text_color=INK, font=self.font(22, "bold")).pack(pady=(0, 20))
        self.loading_bar = ctk.CTkProgressBar(
            center, width=260, height=4, corner_radius=2, mode="indeterminate",
            fg_color=BORDER, progress_color=ACCENT
        )
        self.loading_bar.pack()
        self.loading_bar.start()
        self.loading_label = ctk.CTkLabel(
            center, text="Loading road network…", text_color=MUTED, font=self.font(13)
        )
        self.loading_label.pack(pady=(20, 0))

    @staticmethod
    def load_backend():
        from backend import load_data, location_search, find_nearest_facilities
        graph, facilities = load_data(debug=False)
        return graph, facilities, location_search, find_nearest_facilities

    def on_backend_loaded(self, loaded):
        self.graph, self.facilities, self.location_search, self.find_nearest_facilities = loaded
        self.loading_bar.stop()
        self.loading_view.destroy()
        self.build_main_view()

    def on_backend_failed(self, error: Exception):
        self.loading_bar.stop()
        self.loading_bar.pack_forget()
        self.loading_label.configure(text=f"Couldn't load data: {error}", wraplength=420)

    def build_main_view(self):
        self.grid_columnconfigure(2, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, width=SIDEBAR_WIDTH, corner_radius=0, fg_color=WHITE)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.pack_propagate(False)
        ctk.CTkFrame(self, width=1, corner_radius=0, fg_color=BORDER).grid(row=0, column=1, sticky="ns")

        self.search_box = ctk.CTkFrame(sidebar, height=46, corner_radius=12, fg_color=SUBTLE,
                                       border_width=0, border_color=ACCENT)
        self.search_box.pack(fill="x", padx=20, pady=(20, 0))
        self.search_box.pack_propagate(False)
        ctk.CTkLabel(self.search_box, text="", image=self.ui_icon("search", 18), width=18).pack(
            side="left", padx=(14, 4))
        self.search_entry = ctk.CTkEntry(
            self.search_box, border_width=0, fg_color=SUBTLE, text_color=INK,
            placeholder_text="Search", placeholder_text_color=MUTED, font=self.font(15)
        )
        self.search_entry.pack(side="left", fill="both", expand=True, pady=6)
        ctk.CTkButton(
            self.search_box, text="", image=self.ui_icon("clear", 16), width=34, height=34, corner_radius=8,
            fg_color="transparent", hover_color=SUBTLE_HOVER, command=self.clear
        ).pack(side="right", padx=6)
        self.search_entry.bind("<Return>", lambda _: self.search())
        self.search_entry.bind("<FocusIn>", lambda _: self.set_search_focus(True))
        self.search_entry.bind("<FocusOut>", lambda _: self.set_search_focus(False))

        self.matches_frame = ctk.CTkFrame(sidebar, corner_radius=12, fg_color=WHITE, border_width=1,
                                          border_color=BORDER)
        self.status_label = ctk.CTkLabel(sidebar, text="", text_color=MUTED, font=self.font(13), anchor="w")

        self.tabs = ctk.CTkSegmentedButton(
            sidebar, values=list(TABS), height=36, corner_radius=10, font=self.font(13),
            fg_color=SUBTLE, selected_color=WHITE, selected_hover_color=WHITE,
            unselected_color=SUBTLE, unselected_hover_color=SUBTLE_HOVER,
            text_color=INK, command=lambda _: self.find_facilities()
        )
        self.tabs.set("All")

        self.results_frame = ctk.CTkScrollableFrame(
            sidebar, fg_color=WHITE, corner_radius=0,
            scrollbar_button_color=BORDER, scrollbar_button_hover_color=SUBTLE_HOVER
        )
        self.sidebar = sidebar

        map_holder = ctk.CTkFrame(self, corner_radius=0, fg_color=SUBTLE)
        map_holder.grid(row=0, column=2, sticky="nsew")
        self.map = tkintermapview.TkinterMapView(map_holder, corner_radius=0)
        self.map.pack(fill="both", expand=True)
        self.map.set_tile_server(TILE_SERVER, max_zoom=19)
        self.map.set_position(*PA_CENTER)
        self.map.set_zoom(PA_ZOOM)
        ctk.CTkLabel(
            map_holder, text="© OpenStreetMap contributors", fg_color=WHITE, text_color=MUTED,
            font=self.font(11), height=18, corner_radius=0
        ).place(relx=1.0, rely=1.0, anchor="se")

        self.search_entry.focus_set()

    def set_search_focus(self, focused: bool):
        color = WHITE if focused else SUBTLE
        self.search_box.configure(fg_color=color, border_width=2 if focused else 0)
        self.search_entry.configure(fg_color=color)

    def set_status(self, text: str):
        if text:
            self.status_label.configure(text=text)
            self.status_label.pack(fill="x", padx=24, pady=(12, 0), after=self.search_box)
        else:
            self.status_label.pack_forget()

    def hide_matches(self):
        for child in self.matches_frame.winfo_children():
            child.destroy()
        self.matches_frame.pack_forget()

    def search(self):
        query = self.search_entry.get().strip()
        if not query:
            return
        self.hide_matches()
        coordinates = COORDINATE_PATTERN.match(query)
        if coordinates:
            self.choose_origin(query, float(coordinates.group(1)), float(coordinates.group(2)))
            return
        self.request_id += 1
        self.set_status("Searching…")
        self.run_in_background(
            lambda: self.location_search(query), self.on_matches, self.on_search_failed, self.request_id
        )

    def on_matches(self, matches: list):
        self.set_status("")
        if not matches:
            self.set_status("No matches in Pennsylvania")
        elif len(matches) == 1:
            address, (latitude, longitude) = matches[0]
            self.choose_origin(address.partition(", ")[0], latitude, longitude)
        else:
            for match in matches:
                MatchRow(self.matches_frame, self, match).pack(fill="x", padx=4, pady=(4, 0))
            ctk.CTkFrame(self.matches_frame, height=4, fg_color="transparent").pack()
            self.matches_frame.pack(fill="x", padx=20, pady=(8, 0), after=self.search_box)

    def on_search_failed(self, error: Exception):
        self.set_status("Location search is unavailable. Check your connection.")

    def choose_origin(self, label: str, latitude: float, longitude: float):
        south, north, west, east = PA_BOUNDS
        if not (south <= latitude <= north and west <= longitude <= east):
            self.set_status("Location is outside Pennsylvania")
            return
        self.hide_matches()
        self.search_entry.delete(0, "end")
        self.search_entry.insert(0, label)
        self.origin = (latitude, longitude)
        self.focus_set()
        self.tabs.pack(fill="x", padx=20, pady=(14, 0), after=self.search_box)
        self.find_facilities()

    def find_facilities(self):
        if self.origin is None:
            return
        category = TABS[self.tabs.get()]
        facilities = self.facilities if category is None else self.facilities[self.facilities["category"] == category]
        latitude, longitude = self.origin
        self.request_id += 1
        self.set_status("Finding nearest facilities…")
        self.run_in_background(
            lambda: self.find_nearest_facilities(self.graph, facilities, latitude, longitude, limit=RESULT_LIMIT),
            self.on_results, self.on_find_failed, self.request_id
        )

    def on_results(self, results: list):
        self.results = results
        self.selected = 0
        self.set_status("" if results else "No facilities found")
        self.results_frame.pack(fill="both", expand=True, padx=(8, 8), pady=(10, 12))
        self.draw_results()
        self.draw_map(fit_all=True)

    def on_find_failed(self, error: Exception):
        self.set_status(f"Couldn't find facilities: {error}")

    def select_result(self, index: int):
        if index == self.selected or index >= len(self.results):
            return
        self.selected = index
        self.draw_results()
        self.draw_map(fit_all=False)

    def draw_results(self):
        for row in self.result_rows:
            row.destroy()
        self.result_rows = [
            ResultRow(self.results_frame, self, index, result, index == self.selected)
            for index, result in enumerate(self.results)
        ]
        for row in self.result_rows:
            row.pack(fill="x", padx=4, pady=1)
        self.results_frame._parent_canvas.yview_moveto(0)

    def clear_map(self):
        for item in self.markers + self.paths:
            item.delete()
        if self.origin_marker is not None:
            self.origin_marker.delete()
        self.markers, self.paths, self.origin_marker = [], [], None

    def draw_map(self, fit_all: bool):
        self.clear_map()
        if self.origin is None:
            return
        scale = self.scale()
        self.pin_images = []

        if self.results:
            route = self.results[self.selected]["route"]
            if len(route) > 1:
                self.paths.append(self.map.set_path(route, color=WHITE, width=round(10 * scale)))
                self.paths.append(self.map.set_path(route, color=ACCENT, width=round(6 * scale)))

        origin_image = draw_origin(scale)
        self.pin_images.append(origin_image)
        self.origin_marker = self.map.set_marker(*self.origin, icon=origin_image, icon_anchor="center")

        order = [i for i in range(len(self.results)) if i != self.selected] + ([self.selected] if self.results else [])
        for index in order:
            result = self.results[index]
            image = draw_pin(str(index + 1), index == self.selected, scale)
            self.pin_images.append(image)
            self.markers.append(self.map.set_marker(
                result["latitude"], result["longitude"], icon=image, icon_anchor="center",
                command=lambda _, i=index: self.select_result(i)
            ))

        points = [self.origin]
        if self.results:
            chosen = self.results if fit_all else [self.results[self.selected]]
            for result in chosen:
                points.extend(result["route"] if not fit_all else [(result["latitude"], result["longitude"])])
        self.fit(points)

    def fit(self, points: list[tuple[float, float]]):
        if len(points) < 2:
            self.map.set_position(*points[0])
            self.map.set_zoom(15)
            return
        latitudes = [p[0] for p in points]
        longitudes = [p[1] for p in points]
        pad_lat = max((max(latitudes) - min(latitudes)) * 0.2, 0.002)
        pad_lon = max((max(longitudes) - min(longitudes)) * 0.2, 0.002)
        self.map.fit_bounding_box(
            (max(latitudes) + pad_lat, min(longitudes) - pad_lon),
            (min(latitudes) - pad_lat, max(longitudes) + pad_lon)
        )

    def clear(self):
        self.request_id += 1
        self.origin = None
        self.results = []
        self.search_entry.delete(0, "end")
        self.hide_matches()
        self.set_status("")
        self.tabs.pack_forget()
        self.tabs.set("All")
        for row in self.result_rows:
            row.destroy()
        self.result_rows = []
        self.results_frame.pack_forget()
        self.clear_map()
        self.map.set_position(*PA_CENTER)
        self.map.set_zoom(PA_ZOOM)
        self.search_entry.focus_set()


def main():
    HealthcareFinderApp().mainloop()


if __name__ == "__main__":
    main()
