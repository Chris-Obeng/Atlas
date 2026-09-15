try:
    from langchain_groq import ChatGroq
    print("langchain-groq is available")
except ImportError:
    print("langchain-groq NOT available")
