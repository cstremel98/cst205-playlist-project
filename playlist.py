import random
from flask import Flask, render_template, redirect, url_for
from datetime import datetime
from urllib.parse import quote

import requests
from flask import Flask, render_template, redirect, url_for, request
from flask_bootstrap import Bootstrap5
from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField
from wtforms.validators import DataRequired
import random

app = Flask(__name__)

# For classroom demonstration only.
# In real applications, use a securely generated secret key
# and keep it out of source control.
app.config['SECRET_KEY'] = 'csumb-otter'

bootstrap = Bootstrap5(app)

class Playlist(FlaskForm):
    song_title = StringField(
        'Song Title',
        validators=[DataRequired()]
    )
    submit_add = SubmitField("Add Song")
    submit_remove = SubmitField("Remove Song")

playlist = []
shuffle_mode = False

def store_song(my_song):
    my_song = my_song.strip()

    # Prevent adding duplicate songs
    for item in playlist:
        if item["song"].strip().lower() == my_song.lower():
            return

    playlist.append(dict(
        song = my_song,
        date = datetime.today()
    ))

def remove_song(my_song):
    for item in playlist:
        if item["song"] == my_song:
            playlist.remove(item)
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


@app.route('/', methods=['GET', 'POST'])
def index():
    form = Playlist()
    if form.validate_on_submit():
        if form.submit_add.data:
            store_song(form.song_title.data)
        if form.submit_remove.data:
            remove_song(form.song_title.data)
        return redirect(url_for('vp'))
    return render_template('index.html', form=form)

@app.route('/view_playlist')
def vp():
    songs = list(playlist)
    if shuffle_mode:
        random.shuffle(songs)
    return render_template('vp.html', playlist=songs, shuffle_mode=shuffle_mode)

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

    return render_template("searching.html", term=term, results=results, error=error)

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