# UI: Tanner
# 'Add' button on song page: Batkhuu
# iTunes API: Eduardo
# GPS and cache: Charles

import csv
import os
import pickle
import random
import time
import requests
from datetime import datetime
from io import StringIO
from urllib.parse import quote

from flask import (
    Flask,
    Response,
    jsonify,
    redirect,
    render_template,
    request,
    url_for
)
from flask_bootstrap import Bootstrap5

from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
from geopy.distance import geodesic

app = Flask(__name__)
app.config['SECRET_KEY'] = 'csumb-otter'
bootstrap = Bootstrap5(app)

# === GPS ====================================================================
# Charles
# Uses Python libraries and API to grab user location (with permission) as GPS, convert to MusicBrainz readable, grab all artists within the range (MusicBrainz has 'nearby areas'), convert their locations back into GPS, calculate distance, then exclude artists outside the chosen radius. 
MUSICBRAINZ_HEADERS = {
    "User-Agent": "Soundroom (cstremel@csumb.edu)",
    "Accept": "application/json"
}

# Adhere to MusicBrainz request rate.
# Before this, I got locked out very quickly.
MUSICBRAINZ_MIN_INTERVAL = 1.1
last_musicbrainz_request = 0.0

geocoder = Nominatim(
    user_agent="Soundroom (cstremel@csumb.edu)",
)

# Similar to MusicBrainz limiter.
geocode_request = RateLimiter(
    geocoder.geocode,
    min_delay_seconds=1
)
reverse_geocode_request = RateLimiter(
    geocoder.reverse,
    min_delay_seconds=1
)

# Convert location name into coordinates for use in calculation.
def geocode_artist_area(place_name):
    if not place_name:
        return None

    place_name = place_name.strip()
    cache = load_location_cache()

    if place_name in cache:
        return cache[place_name]

    location = geocode_request(place_name)

    if location is None:
        cache[place_name] = None
        save_location_cache(cache)
        return None

    coordinates = {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "display_name": location.address
    }

    cache[place_name] = coordinates
    save_location_cache(cache)

    return coordinates

# Default to 50 miles radius.
RADIUS_MILES = 50

# Calculates distance after all conversions.
def calculate_distance_miles(
    user_latitude,
    user_longitude,
    artist_coordinates
):
    if not artist_coordinates:
        return None

    user_point = (
        user_latitude,
        user_longitude
    )

    artist_point = (
        artist_coordinates["latitude"],
        artist_coordinates["longitude"]
    )

    return round(
        geodesic(user_point, artist_point).miles,
        1
    )

# Convert user GPS into area for MusicBrainz.
def get_user_area(latitude, longitude):
    location = reverse_geocode_request(
        (latitude, longitude),
        exactly_one=True,
        language="en"
    )

    if location is None:
        return None

    address = location.raw.get("address", {})
    city = (
        address.get("city")
        or address.get("town")
        or address.get("village")
        or address.get("municipality")
        or address.get("city_district")
        or address.get("suburb")
        or address.get("county")
        or address.get("state_district")
        or address.get("state")
    )

    return {
        "city": city,
        "county": address.get("county"),
        "state": address.get("state"),
        "country": address.get("country"),
        "display_name": location.address
    }

# MusicBrainz search.
def search_musicbrainz_artists(area_names):
    global last_musicbrainz_request

    area_names = sorted({
        area_name.strip()
        for area_name in area_names
        if area_name and area_name.strip()
    })

    cache_key = "|".join(area_names).casefold()
    cache = load_musicbrainz_cache()

    if cache_key in cache:
        return cache[cache_key]

    area_queries = []

    for area_name in area_names:
        if area_name:
            area_queries.append(
                f'(area:"{area_name}" '
                f'OR beginarea:"{area_name}")'
            )

    if not area_queries:
        return []

    params = {
        "query": " OR ".join(area_queries),
        "fmt": "json",
        "limit": 25
    }

    for attempt in range(3):
        elapsed = time.monotonic() - last_musicbrainz_request
        wait_time = MUSICBRAINZ_MIN_INTERVAL - elapsed

        if wait_time > 0:
            time.sleep(wait_time)

        response = requests.get(
            "https://musicbrainz.org/ws/2/artist",
            params=params,
            headers=MUSICBRAINZ_HEADERS,
            timeout=10
        )
        last_musicbrainz_request = time.monotonic()

        if response.status_code in {429, 503}:
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue

        response.raise_for_status()

        artists = response.json().get("artists", [])
        cache[cache_key] = artists
        save_musicbrainz_cache(cache)
        return artists

    return []
# ============================================================================

# === CACHING ================================================================
# Charles
# Pickle cache operations.
LOCATION_CACHE = "locations.pkl"
MUSICBRAINZ_CACHE = "musicbrainz.pkl"
PLAYLIST_CACHE = "playlist.pkl"
TITLE_CACHE = "title.pkl"


def load_location_cache():
    if not os.path.exists(LOCATION_CACHE):
        return {}

    try:
        with open(LOCATION_CACHE, "rb") as file:
            cache = pickle.load(file)

        return cache if isinstance(cache, dict) else {}

    except (
        EOFError,
        pickle.UnpicklingError,
        AttributeError
    ):
        return {}


def save_location_cache(cache):
    with open(LOCATION_CACHE, "wb") as file:
        pickle.dump(cache, file)


def load_musicbrainz_cache():
    if not os.path.exists(MUSICBRAINZ_CACHE):
        return {}

    try:
        with open(MUSICBRAINZ_CACHE, "rb") as file:
            cache = pickle.load(file)

        return cache if isinstance(cache, dict) else {}

    except (
        EOFError,
        pickle.UnpicklingError,
        AttributeError
    ):
        return {}


def save_musicbrainz_cache(cache):
    with open(MUSICBRAINZ_CACHE, "wb") as file:
        pickle.dump(cache, file)


def load_playlist():
    if not os.path.exists(PLAYLIST_CACHE):
        return []

    try:
        with open(PLAYLIST_CACHE, "rb") as file:
            cache = pickle.load(file)

        return cache if isinstance(cache, list) else []

    except (
        EOFError,
        pickle.UnpicklingError,
        AttributeError
    ):
        return []


def save_playlist_cache():
    with open(PLAYLIST_CACHE, "wb") as file:
        pickle.dump(playlist, file)


def load_playlist_title():
    if not os.path.exists(TITLE_CACHE):
        return "My Playlist"

    try:
        with open(TITLE_CACHE, "rb") as file:
            title = pickle.load(file)

        return title if isinstance(title, str) else "My Playlist"

    except (
        EOFError,
        pickle.UnpicklingError,
        AttributeError
    ):
        return "My Playlist"


def save_playlist_title(title):
    with open(TITLE_CACHE, "wb") as file:
        pickle.dump(title, file)
# ============================================================================

# === ITUNES =================================================================
# Eduardo
def search_itunes_artist_tracks(artist_name, limit=5):
    response = requests.get(
        "https://itunes.apple.com/search",
        params={
            "term": artist_name,
            "media": "music",
            "entity": "song",
            "attribute": "artistTerm",
            "limit": limit,
            "country": "US"
        },
        timeout=10
    )
    response.raise_for_status()

    tracks = []

    for track in response.json().get("results", []):
        if track.get("artistName", "").casefold() != artist_name.casefold():
            continue

        tracks.append({
            "artist_name": track.get("artistName"),
            "track_name": track.get("trackName"),
            "collection_name": track.get("collectionName"),
            "artwork_url": track.get("artworkUrl100"),
            "track_url": track.get("trackViewUrl")
        })

    return tracks
# ============================================================================

playlist = load_playlist()
playlist_title = load_playlist_title()
shuffle_mode = False


def store_song(my_song):
    my_song = my_song.strip()

    # Prevent adding duplicate songs
    for item in playlist:
        if item["song"].strip().lower() == my_song.lower():
            return

    #Add song to list object
    item = dict(
            song = my_song,
            date = datetime.today()
    )
    item.update(metadata_itunes(my_song))

    playlist.append(item)

    # Pickle cache
    save_playlist_cache()

def remove_song(my_song):
    for item in playlist:
        if item["song"] == my_song:
            playlist.remove(item)
            save_playlist_cache()
            return
    print(f"{my_song} not found.")

def search_itunes(term, limit):
    endpoint = "https://itunes.apple.com/search"
    payload = {
        "term": term,
        "media": "music",
        "entity": "song",
        "limit": limit,
        "country": "US"
    }
    response = requests.get(endpoint, params=payload, timeout=5)
    response.raise_for_status()
    data = response.json()
    return data.get("results") or []

def metadata_itunes(title):
    parts = title.split(" - ", 1)

    if len(parts) == 2:
        artist_name = parts[0].strip()
        track_name = parts[1].strip()

        search_terms = [
            f"{artist_name} {track_name}",
            track_name
        ]
    else:
        artist_name = None
        track_name = title.strip()
        search_terms = [track_name]

    selected_track = None

    for search_term in search_terms:
        try:
            results = search_itunes(search_term, 25)
        except requests.RequestException:
            continue

        for result in results:
            result_artist = result.get(
                "artistName",
                ""
            ).casefold()

            result_track = result.get(
                "trackName",
                ""
            ).casefold()

            if artist_name is not None:
                is_match = (
                    result_artist == artist_name.casefold()
                    and result_track == track_name.casefold()
                )
            else:
                is_match = (
                    result_track == track_name.casefold()
                )

            if is_match and result.get("artworkUrl100"):
                selected_track = result
                break

        if selected_track is None:
            selected_track = next(
                (
                    result for result in results
                    if result.get("artworkUrl100")
                ),
                None
            )

        if selected_track is not None:
            break

    if selected_track is None:
        return {
            "artwork_url": None,
            "collection_name": None,
            "track_url": None
        }

    return {
        "artwork_url": selected_track.get("artworkUrl100"),
        "collection_name": selected_track.get("collectionName"),
        "track_url": selected_track.get("trackViewUrl")
    }


def update_metadata():
    changed = False

    for item in playlist:
        if item.get("artwork_url") and item.get("track_url"):
            continue

        item.update(
            metadata_itunes(item["song"])
        )

        changed = True

    if changed:
        save_playlist_cache()

@app.route("/lyrics")
def lyrics():
    artist = request.args.get("artist", "").strip()
    title = request.args.get("title", "").strip()
    lyrics_text = None
    error = None

    if artist and title:
        artist_path = quote(artist, safe="")
        title_path = quote(title, safe="")
        endpoint = f"https://api.lyrics.ovh/v1/{artist_path}/{title_path}"

        try:
            response = requests.get(endpoint, timeout=5)
            if response.status_code == 404:
                error = "Lyrics not found."
            else:
                response.raise_for_status()
                data = response.json()
                lyrics_text = data.get("lyrics")
                if not lyrics_text:
                    error = "Lyrics not found."
        except requests.RequestException:
            error = "Error fetching lyrics."
    return render_template("lyrics.html", artist=artist, title=title, lyrics=lyrics_text, error=error)


@app.route('/')
def index():
    return render_template('index.html')

@app.post('/api/playlist-title')
def update_title():
    data = request.get_json(silent=True) or {}
    new_title = data.get("title", "").strip()

    if not new_title:
        return jsonify({
            "error": "Playlist title cannot be empty."
        }), 400

    if len(new_title) > 80:
        return jsonify({
            "error": "Playlist title must be 80 characters or fewer."
        }), 400

    save_playlist_title(new_title)

    return jsonify({
        "success": True,
        "title": new_title
    })


@app.post('/remove-song')
def remove_song_from_playlist():
    song = request.form.get("song", "").strip()

    if song:
        remove_song(song)

    return redirect(url_for("vp"))

@app.route('/view_playlist')
def vp():
    update_metadata()

    songs = list(playlist)
    if shuffle_mode:
        random.shuffle(songs)
    return render_template('vp.html', playlist=songs, shuffle_mode=shuffle_mode, playlist_title = load_playlist_title())


@app.route('/export/playlist.csv')
def export_playlist_csv():
    output = StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Artist",
        "Song",
        "Album",
        "iTunes URL"
    ])

    for item in playlist:
        parts = item["song"].split(" - ", 1)

        if len(parts) == 2:
            artist_name, song_title = parts
        else:
            artist_name = ""
            song_title = item["song"]

        writer.writerow([
            artist_name,
            song_title,
            item.get("collection_name", ""),
            item.get("track_url", "")
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
                "attachment; filename=playlist.csv"
        }
    )

@app.route('/toggle_shuffle')
def toggle_shuffle():
    global shuffle_mode
    shuffle_mode = not shuffle_mode
    return redirect(url_for('vp'))

@app.route("/searching")
def searching():
    term = request.args.get("q", "").strip()
    results = []
    error = None

    if term:
        try:
            results = search_itunes(term, 20)

            if not results:
                error = "No songs found."

        except requests.RequestException:
            error = "Error fetching search results."

    return render_template(
        'searching.html',
        term=term,
        results=results,
        error=error
    )

@app.route("/track")
def track_details():
    artist = request.args.get("artist", "").strip()
    title = request.args.get("title", "").strip()

    if not artist or not title:
        return redirect(url_for("searching"))

    track = None
    error = None

    try:
        results = search_itunes(f"{artist} {title}", 1)
        if results:
            track = results[0]
        else:
            error = "Track not found."
    except requests.RequestException:
        error = "Error fetching track details."

    return render_template("track.html", artist=artist, title=title, track=track, error=error)

@app.route("/discover")
def discover():
    genres = ["Pop", "Rock", "Hip-Hop", "Jazz", "Classical", "Metal", "Rap", "Country", "Electronic", "R&B"]
    categories = []

    for genre in genres:
        songs = []
        error = None

        try:
            songs = search_itunes(genre, 50)
            random.shuffle(songs)
        except requests.RequestException:
            error = "Error fetching songs."
        categories.append({
            "genre": genre,
            "songs": songs[:10],
            "error": error
        })

    return render_template("discover.html", categories=categories)

@app.route("/gps")
def gps():
    return render_template("gps.html")


@app.post("/api/nearby-artists")
def api_nearby_artists():
    data = request.get_json(silent=True) or {}

    try:
        latitude = float(data["latitude"])
        longitude = float(data["longitude"])
        radius_miles = float(data.get("radius_miles", RADIUS_MILES))
    except (KeyError, TypeError, ValueError):
        return jsonify({
            "error": "Valid location and radius are required."
        }), 400

    if not -90 <= latitude <= 90:
        return jsonify({"error": "Invalid latitude."}), 400

    if not -180 <= longitude <= 180:
        return jsonify({"error": "Invalid longitude."}), 400

    if not 1 <= radius_miles <= 500:
        return jsonify({
            "error": "Radius must be between 1 and 500 miles."
        }), 400

    try:
        user_area = get_user_area(latitude, longitude)

        if not user_area or not user_area.get("city"):
            return jsonify({
                "error": "Unable to determine a nearby search area."
            }), 502

        candidates = search_musicbrainz_artists([
            user_area.get("city"),
            user_area.get("county"),
            user_area.get("state")
        ])

        artists = []
        seen_ids = set()

        for artist in candidates:
            artist_type = artist.get("type")
            artist_id = artist.get("id")
            artist_name = artist.get("name", "")

            if artist_type not in {"Person", "Group"}:
                continue

            if not artist_id or artist_id in seen_ids:
                continue

            area = artist.get("area") or {}
            begin_area = artist.get("begin-area") or {}
            area_name = (
                begin_area.get("name")
                or area.get("name")
            )

            if not area_name:
                continue

            coordinates = geocode_artist_area(area_name)

            if not coordinates:
                continue

            distance_miles = calculate_distance_miles(
                latitude,
                longitude,
                coordinates
            )

            if distance_miles is None or distance_miles > radius_miles:
                continue

            tracks = search_itunes_artist_tracks(artist_name)

            if not tracks:
                continue

            artists.append({
                "name": artist_name,
                "type": artist_type,
                "musicbrainz_id": artist_id,
                "area": area_name,
                "coordinates": coordinates,
                "distance_miles": distance_miles,
                "tracks": tracks
            })

            seen_ids.add(artist_id)

        return jsonify({
            "latitude": latitude,
            "longitude": longitude,
            "area": user_area,
            "radius_miles": radius_miles,
            "candidate_count": len(candidates),
            "artists": artists
        })

    except requests.HTTPError as error:
        if error.response is not None and error.response.status_code in {
            429,
            503
        }:
            return jsonify({
                "error": (
                    "MusicBrainz is temporarily busy. "
                    "Please wait a moment and try again."
                )
            }), 503

        print("Nearby artist HTTP error:", repr(error), flush=True)

        return jsonify({
            "error": "A music service request failed."
        }), 502

    except requests.RequestException as error:
        print("Nearby artist request error:", repr(error), flush=True)

        return jsonify({
            "error": "Unable to reach a music service."
        }), 502

    except Exception as error:
        print("Nearby artist error:", repr(error), flush=True)

        return jsonify({
            "error": "Unable to generate a nearby playlist."
        }), 502

@app.post("/api/add-song")
def api_add_song():
    data = request.get_json(silent=True) or {}
    artist_name = data.get("artist_name", "").strip()
    track_name = data.get("track_name", "").strip()

    if not artist_name or not track_name:
        return jsonify({
            "error": "Artist name and track name are required."
        }), 400

    song = f"{artist_name} - {track_name}"
    store_song(song)

    return jsonify({
        "success": True,
        "song": song
    })
