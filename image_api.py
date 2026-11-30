from flask import Flask, request, jsonify
import requests
import re
from html import unescape

app = Flask(__name__)

Wikimedia = "https://commons.wikimedia.org/w/api.php"

Imagesizes = {"small": 320, "medium": 640, "large": 1024}

PLACEHOLDER_URL = "https://placehold.co/640x400.png?text=Image+Unavailable"


# Search settings that are the same for every request to Wikimedia Commons
BASE_SEARCH_SETTINGS = {
    "action": "query",
    "format": "json",
    "generator": "search",
    "gsrnamespace": 6,
    "gsrlimit": 10,
    "prop": "imageinfo",
    "iiprop": "url|mime|extmetadata",
    "iiextmetadatafilter": "ImageDescription",
}

REQUEST_HEADERS = {"User-Agent": "CS361ImageMicroservice/1.0 (student project)"}


def search_wikimedia(keyword, size):
    """Ask Wikimedia Commons for images matching the keyword. Returns the result pages, or None."""
    settings = dict(BASE_SEARCH_SETTINGS)
    settings["gsrsearch"] = keyword
    settings["iiurlwidth"] = Imagesizes[size]
    try:
        response = requests.get(Wikimedia, params=settings, headers=REQUEST_HEADERS, timeout=10)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError):
        return None
    return data.get("query", {}).get("pages", {})


def clean_description(image, resultspage, keyword):
    """Turn an image's description into plain alt text, with fallbacks if it is empty."""
    details = image.get("extmetadata", {})
    description = details.get("ImageDescription", {}).get("value", "")
    description = re.sub(r"<[^>]+>", " ", description)
    description = " ".join(unescape(description).split())
    if not description:
        description = resultspage.get("title", "").replace("File:", "")
        description = description.rsplit(".", 1)[0].replace("_", " ")
    if not description:
        description = "Image related to " + keyword
    return description[:500]


def get_usable_image(resultspage):
    """Return a result page's image info if it is an image with a URL, otherwise None."""
    images = resultspage.get("imageinfo", [])
    if not images:
        return None
    image = images[0]
    if not image.get("mime", "").startswith("image/"):
        return None
    if not (image.get("thumburl") or image.get("url")):
        return None
    return image


def find_image(keyword, size):
    """Return the first usable image for the keyword as {"url", "alt"}, or None."""
    searchresults = search_wikimedia(keyword, size)
    if searchresults is None:
        return None
    for resultspage in searchresults.values():
        image = get_usable_image(resultspage)
        if image is not None:
            image_url = image.get("thumburl") or image.get("url")
            return {"url": image_url, "alt": clean_description(image, resultspage, keyword)}
    return None


def build_result(keyword, image):
    """Build the JSON response, using the placeholder if no image was found."""
    is_placeholder = image is None
    if is_placeholder:
        image = {"url": PLACEHOLDER_URL, "alt": "Image unavailable placeholder"}
    return {
        "keyword_searched": keyword,
        "image_url": image["url"],
        "alt_text": image["alt"],
        "is_placeholder": is_placeholder,
    }


@app.route("/image", methods=["GET"])
def get_image():
    keyword = request.args.get("keyword", "").strip().lower()
    size = request.args.get("size", "medium").lower()
    if not keyword:
        return jsonify({"error": "Keyword parameter is required"}), 400
    if size not in Imagesizes:
        size = "medium"
    image = find_image(keyword, size)
    return jsonify(build_result(keyword, image)), 200


if __name__ == "__main__":
    app.run(port=5004, debug=True)
