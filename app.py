import base64
import pandas as pd
import requests
import streamlit as st
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

st.set_page_config(page_title="GeniusX", page_icon="🎬")
st.title("🎬 Movie Recommender System")

TMDB_API_KEY = "4ba10b19e27e128814cbc0b98281f1b4"
FALLBACK_POSTER = "https://placehold.co/300x450?text=No+Image"


def add_bg_from_local(image_path: str):
    try:
        with open(image_path, "rb") as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode()

        st.markdown(
            f"""
            <style>
            .stApp {{
                background-image: url("data:image/jpeg;base64,{encoded_string}");
                background-size: cover;
                background-repeat: no-repeat;
                background-position: center;
                background-attachment: fixed;
                color: white;
            }}

            .stApp h1,
            .stApp h2,
            .stApp h3,
            .stApp h4,
            .stApp h5,
            .stApp h6 {{
                color: white;
            }}

            div.stButton > button {{
                color: white;
                background-color: red;
                border-radius: 8px;
                font-weight: bold;
                border: none;
            }}

            div.stButton > button:hover {{
                background-color: darkred;
            }}

            @media only screen and (max-width: 768px) {{
                .stApp {{
                    background-size: cover;
                    background-position: center;
                    background-attachment: scroll;
                }}
            }}
            </style>
            """,
            unsafe_allow_html=True,
        )
    except FileNotFoundError:
        pass


add_bg_from_local("image.jpeg")


@st.cache_data(show_spinner="Loading plenty of movies from TMDB...")
def load_movies_and_similarity(max_pages: int = 15):
    """Fetches ~20 movies per page from TMDB popular movies and builds similarity."""
    rows = []
    for page in range(1, max_pages + 1):
        try:
            resp = requests.get(
                "https://api.themoviedb.org/3/movie/popular",
                params={"api_key": TMDB_API_KEY, "language": "en-US", "page": page},
                timeout=8,
            )
            data = resp.json()
            for m in data.get("results", []):
                title = m.get("title")
                if not title:
                    continue
                overview = m.get("overview", "")
                genre_ids = " ".join(str(g) for g in m.get("genre_ids", []))
                poster_path = m.get("poster_path")
                poster_url = (
                    f"https://image.tmdb.org/t/p/w500{poster_path}"
                    if poster_path
                    else FALLBACK_POSTER
                )
                rows.append(
                    {
                        "movie_id": m.get("id"),
                        "title": title,
                        "poster_url": poster_url,
                        "release_date": m.get("release_date") or "Not Available",
                        "tags": f"{title} {overview} {genre_ids}",
                    }
                )
        except Exception:
            continue

    df = pd.DataFrame(rows).drop_duplicates(subset=["title"]).reset_index(drop=True)
    if df.empty:
        return df, None

    vectorizer = TfidfVectorizer(stop_words="english")
    tfidf_matrix = vectorizer.fit_transform(df["tags"])
    sim_matrix = cosine_similarity(tfidf_matrix)
    return df, sim_matrix


@st.cache_data(show_spinner=False)
def fetch_trailer(movie_id: int) -> str:
    try:
        response = requests.get(
            f"https://api.themoviedb.org/3/movie/{movie_id}/videos",
            params={"api_key": TMDB_API_KEY, "language": "en-US"},
            timeout=5,
        )
        data = response.json()
        for video in data.get("results", []):
            if (
                video.get("site") == "YouTube"
                and video.get("type") == "Trailer"
                and video.get("official")
            ):
                return f"https://www.youtube.com/watch?v={video['key']}"
        for video in data.get("results", []):
            if video.get("site") == "YouTube":
                return f"https://www.youtube.com/watch?v={video['key']}"
    except Exception:
        pass
    return "https://www.youtube.com"


@st.cache_data(show_spinner=False)
def details(movie_id: int, fallback_release_date: str = "Not Available"):
    director = "Not Available"
    main_actor = "Not Available"
    release_date = fallback_release_date
    try:
        movie_response = requests.get(
            f"https://api.themoviedb.org/3/movie/{movie_id}",
            params={"api_key": TMDB_API_KEY, "language": "en-US"},
            timeout=5,
        ).json()
        release_date = movie_response.get("release_date") or fallback_release_date

        credits_response = requests.get(
            f"https://api.themoviedb.org/3/movie/{movie_id}/credits",
            params={"api_key": TMDB_API_KEY},
            timeout=5,
        ).json()

        for person in credits_response.get("crew", []):
            if person.get("job") == "Director":
                director = person.get("name", "Not Available")
                break

        cast_list = credits_response.get("cast", [])
        if cast_list:
            main_actor = cast_list[0].get("name", "Not Available")
    except Exception:
        pass

    return main_actor, director, release_date


def recommend(movie_title: str, df: pd.DataFrame, sim_matrix, count: int = 12):
    matches = df[df["title"] == movie_title]
    if matches.empty:
        return [], [], [], []

    movie_index = matches.index[0]
    distances = list(enumerate(sim_matrix[movie_index]))
    movies_list = sorted(distances, key=lambda x: x[1], reverse=True)[1 : count + 1]

    recommended_details = []
    recommended_movies = []
    recommended_movie_posters = []
    recommended_movie_trailers = []

    for idx, _ in movies_list:
        row = df.iloc[idx]
        m_id = int(row["movie_id"])
        recommended_details.append(details(m_id, row["release_date"]))
        recommended_movies.append(row["title"])
        recommended_movie_posters.append(row["poster_url"])
        recommended_movie_trailers.append(fetch_trailer(m_id))

    return (
        recommended_details,
        recommended_movies,
        recommended_movie_posters,
        recommended_movie_trailers,
    )


movies, similarity = load_movies_and_similarity(max_pages=15)

if movies.empty or similarity is None:
    st.error("Could not load movies from TMDB right now. Please check your connection or API key.")
else:
    st.subheader("✨ Explore Top Movie Recommendations")
    selected_movie_name = st.selectbox(
        "Select a movie",
        movies["title"].values,
        label_visibility="collapsed",
    )

    if st.button("Recommend"):
        details_list, names, posters, trailers = recommend(
            selected_movie_name, movies, similarity, count=12
        )

        i = 0
        while i < len(names):
            cols = st.columns(4)
            for col in cols:
                if i < len(names):
                    with col:
                        st.markdown(
                            f"<h5 style='text-align:center; min-height:60px'>{names[i]}</h5>",
                            unsafe_allow_html=True,
                        )
                        st.markdown(
                            f"""
                            <a href="{trailers[i]}" target="_blank">
                                <img src="{posters[i]}" style="width:100%; border-radius:10px;">
                            </a>
                            """,
                            unsafe_allow_html=True,
                        )
                        with st.expander("🎬 Movie Details"):
                            main_actor, director, release_date = details_list[i]
                            st.markdown(
                                f"""
                                🎬 <b>Title:</b> {names[i]}<br>
                                🦸🏼 <b>Character:</b> {main_actor}<br>
                                🎬 <b>Director:</b> {director}<br>
                                📅 <b>Release Date:</b> {release_date}<br>
                                """,
                                unsafe_allow_html=True,
                            )
                    i += 1

# Telegram & Streaming Links
telegram_link1 = "tg://resolve?domain=Isfjyhehbot"
telegram_link2 = "tg://resolve?domain=M4MoviezzBot"

st.title("🍿 Start Streaming Now")
st.subheader("Redirects to our Telegram bot where you can search, watch, or download movies")
st.markdown(
    "<i>Select a Telegram bot to unlock unlimited movies for streaming or download</i>",
    unsafe_allow_html=True,
)
st.link_button("🎬 BOT 1!", telegram_link1)
st.link_button("🎬 BOT 2!", telegram_link2)

st.markdown(
    "<i>Website where you can download movies without subscription</i>",
    unsafe_allow_html=True,
)
st.link_button("🎬 Moviesmode!", "https://moviesmod.cards/")
st.link_button("🎬 Vegamovies!", "https://vega-r.com/hollywood-movies/")
