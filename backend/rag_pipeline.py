from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import FAISS

from .utils import get_transcript

# Cache for storing vector stores
CACHE = {}


def build_vector_store(text):
    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=100)
    docs = splitter.create_documents([text])

    embeddings = OpenAIEmbeddings()
    db = FAISS.from_documents(docs, embeddings)
    return db



def rag_answer(video_id, question):
    if video_id in CACHE:
        db = CACHE[video_id]
    else:
        text = get_transcript(video_id)
        db = build_vector_store(text)
        CACHE[video_id] = db

    docs = db.similarity_search(question, k=4)

    context = " ".join([d.page_content for d in docs])

    llm = ChatOpenAI(temperature=0)

    prompt = f"""
    Answer the question based only on the context below:
    
    {context}
    
    Question: {question}
    """

    response = llm.predict(prompt)

    return response