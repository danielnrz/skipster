import hashlib
import json
import os
from pathlib import Path

import requests

TMDB_API_BASE = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p"


class TMDBError(Exception):
    pass


class TMDBClient:
    def __init__(self, read_access_token=None, cache_root=None):
        self.read_access_token = read_access_token or os.environ.get("TMDB_READ_ACCESS_TOKEN")

        if not self.read_access_token:
            raise TMDBError("TMDB_READ_ACCESS_TOKEN is not set (expected in the environment or a .env file).")

        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {self.read_access_token}",
                "accept": "application/json",
            }
        )

        if cache_root is None:
            xdg_cache_home = os.environ.get("XDG_CACHE_HOME")
            base_cache_dir = Path(xdg_cache_home) if xdg_cache_home else Path.home() / ".cache"
            cache_root = base_cache_dir / "smartplay" / "metadata"

        self.cache_root = Path(cache_root)
        self.cache_root.mkdir(parents=True, exist_ok=True)

        self.portrait_cache_root = self.cache_root.parent / "portraits"
        self.portrait_cache_root.mkdir(parents=True, exist_ok=True)

    def cache_path_for(self, path, params):
        key_source = json.dumps({"path": path, "params": params}, sort_keys=True)
        key = hashlib.sha256(key_source.encode("utf-8")).hexdigest()
        return self.cache_root / f"{key}.json"

    def get(self, path, params=None, use_cache=True):
        params = params or {}
        cache_path = self.cache_path_for(path, params)

        if use_cache and cache_path.exists():
            with open(cache_path, "r", encoding="utf-8") as cache_file:
                return json.load(cache_file)

        response = self.session.get(f"{TMDB_API_BASE}{path}", params=params, timeout=15)

        if response.status_code == 404:
            return None

        response.raise_for_status()
        data = response.json()

        with open(cache_path, "w", encoding="utf-8") as cache_file:
            json.dump(data, cache_file)

        return data

    def search_tv(self, query):
        data = self.get("/search/tv", {"query": query})
        return data.get("results", []) if data else []

    def search_movie(self, query, year=None):
        params = {"query": query}

        if year:
            params["year"] = year

        data = self.get("/search/movie", params)
        return data.get("results", []) if data else []

    def get_tv_episode_credits(self, series_id, season, episode):
        return self.get(f"/tv/{series_id}/season/{season}/episode/{episode}/credits", {})

    def get_tv_aggregate_credits(self, series_id):
        return self.get(f"/tv/{series_id}/aggregate_credits", {})

    def get_movie_credits(self, movie_id):
        return self.get(f"/movie/{movie_id}/credits", {})

    def get_person_images(self, person_id):
        data = self.get(f"/person/{person_id}/images", {})
        return data.get("profiles", []) if data else []

    def download_image(self, file_path, size="h632"):
        """Download a TMDB image (profile photo) to the local portrait cache.

        Returns the local path. Skips the download if already cached --
        TMDB image paths are content-addressed by TMDB itself, so this is safe.
        """
        local_path = self.portrait_cache_root / f"{size}{file_path.replace('/', '_')}"

        if local_path.exists():
            return str(local_path)

        response = self.session.get(f"{TMDB_IMAGE_BASE}/{size}{file_path}", timeout=15)
        response.raise_for_status()

        with open(local_path, "wb") as image_file:
            image_file.write(response.content)

        return str(local_path)
