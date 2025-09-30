import requests
API_URL_RETURN_RELEVANT_CHUNKS = "http://localhost:8000/api/rag/Retrieve-Data"
CHAPTER_STORE_ID = "64700189-268e-466d-b5c3-20f3f6503f6a"

# -------------------- RAG Tool --------------------
def retrieve_textbook_chunk(query, store_id):
    """
    Fetch relevant chunk(s) for a given student question or topic in the tutoring session.
    """
    data = {
        "query": query,
        "store_id": store_id
    }
    try:
        response = requests.post(API_URL_RETURN_RELEVANT_CHUNKS, params=data)
        if response.status_code == 200:
            return response.json()
        else:
            print(f"RAG API error: {response.status_code}, {response.text}")
            return None
    except Exception as e:
        print(f"RAG function error: {str(e)}")
        return None

x = retrieve_textbook_chunk("Summary of chapter 6", CHAPTER_STORE_ID)
print(x)