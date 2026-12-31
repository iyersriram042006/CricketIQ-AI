from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI

from app.core.errors import ErrorHandlingMiddleware
from app.api.player import router as player_router
from app.api.team import router as team_router
from app.api.match import router as match_router
from app.api.venue import router as venue_router
from app.api.delivery import router as delivery_router
from app.api.wicket import router as wicket_router
from app.api.match_squad import router as match_squad_router
from app.api.player_of_match import router as player_of_match_router
from app.api.powerplay import router as powerplay_router
from app.api.extras_breakdown import router as extras_breakdown_router
from app.api.analytics.stats import router as analytics_router
from app.api.scorecard import router as scorecard_router
from app.api.player_profile import router as player_profile_router
from app.api.batting_analytics import router as batting_analytics_router
from app.api.bowling_analytics import router as bowling_analytics_router
from app.api.fielding_analytics import router as fielding_analytics_router
from app.api.advanced_analytics import router as advanced_analytics_router
from app.api.venue_analytics import router as venue_analytics_router
from app.schemas.home import HomeResponse

app = FastAPI(
    title="CricketIQ AI",
    version="1.0.0"
)

# Starlette prepends middleware (last added is outermost), so adding
# ErrorHandlingMiddleware before CORSMiddleware places it INSIDE CORS.
# That ensures sanitized 500/503 JSON responses carry proper CORS headers.
app.add_middleware(ErrorHandlingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "https://cricketiq-ai.netlify.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count"],
)

app.include_router(player_router)
app.include_router(team_router)
app.include_router(match_router)
app.include_router(venue_router)
app.include_router(delivery_router)
app.include_router(wicket_router)
app.include_router(match_squad_router)
app.include_router(player_of_match_router)
app.include_router(powerplay_router)
app.include_router(extras_breakdown_router)
app.include_router(analytics_router)
app.include_router(scorecard_router)
app.include_router(player_profile_router)
app.include_router(batting_analytics_router)
app.include_router(bowling_analytics_router)
app.include_router(fielding_analytics_router)
app.include_router(advanced_analytics_router)
app.include_router(venue_analytics_router)

@app.get("/", response_model=HomeResponse)
def home():
    return {
        "message": "Welcome to CricketIQ AI 🚀"
    }