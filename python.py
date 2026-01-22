from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy import create_engine, Column, Integer, String, Text
from sqlalchemy.orm import sessionmaker, declarative_base, Session
from pydantic import BaseModel
import requests
from bs4 import BeautifulSoup

# =========================
# DATABASE SETUP
# =========================
DATABASE_URL = "sqlite:///./articles.db"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

class Article(Base):
    __tablename__ = "articles"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    link = Column(String(500), unique=True, nullable=False)
    summary = Column(Text)

Base.metadata.create_all(bind=engine)

# =========================
# Pydantic Schemas
# =========================
class ArticleCreate(BaseModel):
    title: str
    link: str
    summary: str

class ArticleResponse(ArticleCreate):
    id: int

    class Config:
        from_attributes = True

# =========================
# SCRAPER
# =========================
def scrape_oldest_articles(limit=5):
    # last page (assumed for phase-1)
    url = "https://beyondchats.com/blogs/page/10/"
    response = requests.get(url, timeout=10)

    soup = BeautifulSoup(response.text, "html.parser")
    articles = soup.find_all("article")[-limit:]

    scraped = []
    for art in articles:
        title = art.find("h2").get_text(strip=True)
        link = art.find("a")["href"]
        summary_tag = art.find("p")
        summary = summary_tag.get_text(strip=True) if summary_tag else ""

        scraped.append({
            "title": title,
            "link": link,
            "summary": summary
        })

    return scraped

# =========================
# FASTAPI APP
# =========================
app = FastAPI(title="BeyondChats Articles API")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# =========================
# SCRAPE & STORE API
# =========================
@app.post("/scrape")
def scrape_and_store(db: Session = Depends(get_db)):
    articles = scrape_oldest_articles()
    inserted = 0

    for art in articles:
        exists = db.query(Article).filter(Article.link == art["link"]).first()
        if not exists:
            db.add(Article(**art))
            inserted += 1

    db.commit()
    return {"inserted_articles": inserted}

# =========================
# CRUD APIs
# =========================
@app.post("/articles", response_model=ArticleResponse)
def create_article(article: ArticleCreate, db: Session = Depends(get_db)):
    db_article = Article(**article.dict())
    db.add(db_article)
    db.commit()
    db.refresh(db_article)
    return db_article

@app.get("/articles", response_model=list[ArticleResponse])
def get_articles(db: Session = Depends(get_db)):
    return db.query(Article).all()

@app.get("/articles/{article_id}", response_model=ArticleResponse)
def get_article(article_id: int, db: Session = Depends(get_db)):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return article

@app.put("/articles/{article_id}", response_model=ArticleResponse)
def update_article(article_id: int, article: ArticleCreate, db: Session = Depends(get_db)):
    db_article = db.query(Article).filter(Article.id == article_id).first()
    if not db_article:
        raise HTTPException(status_code=404, detail="Article not found")

    for key, value in article.dict().items():
        setattr(db_article, key, value)

    db.commit()
    db.refresh(db_article)
    return db_article

@app.delete("/articles/{article_id}")
def delete_article(article_id: int, db: Session = Depends(get_db)):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    db.delete(article)
    db.commit()
    return {"message": "Article deleted successfully"}
