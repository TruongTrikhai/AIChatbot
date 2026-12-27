"""Keep BGE-M3 and the reranker loaded for the service. One JSON request and reply per line.

Runs in the separate CUDA environment, like `encode_queries` and `reranker`, with the same
models and settings.
"""

import json
import os
import sys

if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    replies = os.fdopen(os.dup(1), "w", encoding="utf8")
    os.dup2(2, 1)  # Library messages must not mix with the replies.
    from src.rag.encode_queries import BGEEncoder
    from src.rag.reranker import BGEReranker

    encoder, reranker = BGEEncoder(), BGEReranker()
    print("ready", file=replies, flush=True)
    for line in sys.stdin.buffer:
        request = json.loads(line)
        try:
            if "text" in request:
                result = encoder(request["text"]).tolist()
            else:
                result = reranker([tuple(p) for p in request["pairs"]])
            reply = dict(result=result)
        except (ValueError, RuntimeError) as problem:
            reply = dict(error=type(problem).__name__)
        print(json.dumps(reply), file=replies, flush=True)
