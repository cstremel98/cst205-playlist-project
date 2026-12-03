import random
from flask import Flask, render_template, redirect, url_for
from flask_bootstrap import Bootstrap5
from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField
from wtforms.validators import DataRequired
from datetime import datetime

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

playlist = []
shuffle_mode = False

def store_song(my_song):
    playlist.append(dict(
        song = my_song,
        date = datetime.today()
    ))

@app.route('/', methods=['GET', 'POST'])
def index():
    form = Playlist()
    if form.validate_on_submit():
        store_song(form.song_title.data)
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