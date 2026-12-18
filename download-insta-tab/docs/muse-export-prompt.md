# Muse export prompt

Paste this into **Muse** (the app or muse.ai, the one connected to your Instagram). Fill in the three values on the first lines. It writes one JSON file per batch, which `download-insta-tab` then picks up.

Keep batches at **25 posts** until the first fidelity test passes, then try 50. Long replies are where LLMs start shortening text.

---

```
COLLECTION: <collection name, or "All saved">
SKIP: <shortcodes to leave out, or "none">
RANGE: posts <start> to <end>, counted from the OLDEST save: post 1 is the
first post I ever added to this collection, and the order goes upward in
save time (oldest → newest). Count only the posts left after removing SKIP.
SAVE AS: Google Drive › insta-exports › <collection>_<YYYY-MM-DD>_<start>-<end>.json

Task: for every post in RANGE of my Instagram saved COLLECTION, build ONE JSON
object and save it as a file at SAVE AS. Reply in chat only with the file link
and the counts. Do not change anything on Instagram (read-only).

File format (UTF-8 JSON, no comments, no trailing text):
{
  "schema": "muse-export/1",
  "collection": "<COLLECTION>",
  "range": [<start>, <end>],
  "generated_at": "<ISO 8601 time now>",
  "collection_total_visible": <how many posts you can see in this collection>,
  "posts": [
    {
      "n": <position counted from the OLDEST save: 1 = first post added to the collection>,
      "url": "<full post/reel URL>",
      "shortcode": "<the code after /p/ or /reel/>",
      "type": "reel" | "photo" | "carousel",
      "owner_username": "<username>",
      "posted_at": "<ISO date the post was published, or null>",
      "caption": "<the COMPLETE caption, character for character>",
      "likes": <int or null>,
      "comments_total": <int or null>,
      "top_comments": [
        {
          "rank": <1-6>,
          "username": "<commenter username>",
          "text": "<the COMPLETE comment text, character for character, or null>",
          "likes": <int>,
          "posted_at": "<ISO time or null>",
          "is_creator": <true if the post's owner wrote it>,
          "is_media_only": <true if it is a sticker/GIF/image with no text>
        }
      ]
    }
  ],
  "unavailable": [ { "n": <position>, "url": "<url or null>", "reason": "<why>" } ]
}

Rules — these matter more than speed:
1. COPY TEXT EXACTLY. Captions and comments must be verbatim: every emoji,
   hashtag, line break (as \n), spelling mistake and language as written.
   Never summarise, shorten, translate, paraphrase, or add "…".
2. top_comments = the first 6 comments in Instagram's default "top" order,
   excluding replies. Fewer than 6 is fine if the post has fewer.
3. Never guess. If you cannot see a field, use null. If you cannot open a post,
   put it in "unavailable" instead of "posts".
4. Order is ALWAYS oldest save first (n = 1, 2, 3, ...), everywhere in the
   file. One object per post; no duplicates; never include a SKIP post.
5. If the file would be too long to write completely, stop at the last
   complete post, set "range" to what you actually covered, and tell me the
   next start number in chat.
```

---

## First run: the fidelity test

Before the first real batch, run the prompt with `RANGE: posts 1 to 5` on a collection you know well, then check:

1. Open 2–3 of the posts in the app and compare the captions and comments **word for word**.
2. Run `python download-insta-tab/hybrid.py --check <file>` (to be built). It fetches each caption logged-out and diffs it against Muse's. The match rate is a proxy for how much to trust the comments, which have no logged-out source to check against.

If captions match exactly, scale up. If Muse shortens them, lower the batch size or split the prompt into "list + captions" and "comments only" passes.
