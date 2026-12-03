from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Table,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tmdb_service.db_utils import Base

series_created_by_assoc = Table(
    "series_created_by_assoc",
    Base.metadata,
    Column("series_id", ForeignKey("series.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "created_by_id",
        ForeignKey("series_created_by.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class SeriesCreatedBy(Base):
    __tablename__ = "series_created_by"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    credit_id: Mapped[str | None] = mapped_column(String(255), default=None)
    name: Mapped[str | None] = mapped_column(default=None)
    original_name: Mapped[str | None] = mapped_column(default=None)
    gender: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    profile_path: Mapped[str | None] = mapped_column(String(255), default=None)

    # relationships
    series: Mapped[list["Series"]] = relationship(
        secondary=series_created_by_assoc,
        back_populates="created_by",
        init=False,
        repr=False,
    )


series_genres_assoc = Table(
    "series_genres_assoc",
    Base.metadata,
    Column("series_id", ForeignKey("series.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "genre_id",
        ForeignKey("series_genres.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class SeriesGenres(Base):
    __tablename__ = "series_genres"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str | None] = mapped_column(String(255), default=None)

    # relationships
    series: Mapped[list["Series"]] = relationship(
        secondary=series_genres_assoc,
        back_populates="genres",
        init=False,
        repr=False,
    )


class SeriesLastEpisodeToAir(Base):
    __tablename__ = "series_last_episode_to_air"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str | None] = mapped_column(default=None)
    overview: Mapped[str | None] = mapped_column(default=None)
    vote_average: Mapped[float | None] = mapped_column(default=None)
    vote_count: Mapped[int | None] = mapped_column(BigInteger, default=None)
    air_date: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    episode_number: Mapped[int | None] = mapped_column(default=None)
    episode_type: Mapped[str | None] = mapped_column(default=None)
    production_code: Mapped[str | None] = mapped_column(default=None)
    runtime: Mapped[int | None] = mapped_column(default=None)
    season_number: Mapped[int | None] = mapped_column(default=None)
    show_id: Mapped[int | None] = mapped_column(default=None)
    still_path: Mapped[str | None] = mapped_column(String(255), default=None)

    # relationships
    series: Mapped["Series"] = relationship(
        back_populates="last_episode_to_air",
        init=False,
        uselist=False,
        cascade="all, delete-orphan",
        single_parent=True,
        repr=False,
    )


class SeriesNextEpisodeToAir(Base):
    __tablename__ = "series_next_episode_to_air"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str | None] = mapped_column(default=None)
    overview: Mapped[str | None] = mapped_column(default=None)
    vote_average: Mapped[float | None] = mapped_column(default=None)
    vote_count: Mapped[int | None] = mapped_column(BigInteger, default=None)
    air_date: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    episode_number: Mapped[int | None] = mapped_column(default=None)
    episode_type: Mapped[str | None] = mapped_column(default=None)
    production_code: Mapped[str | None] = mapped_column(default=None)
    runtime: Mapped[int | None] = mapped_column(default=None)
    season_number: Mapped[int | None] = mapped_column(default=None)
    show_id: Mapped[int | None] = mapped_column(default=None)
    still_path: Mapped[str | None] = mapped_column(String(255), default=None)

    # relationships
    series: Mapped["Series"] = relationship(
        back_populates="next_episode_to_air",
        init=False,
        uselist=False,
        cascade="all, delete-orphan",
        single_parent=True,
        repr=False,
    )


series_networks_assoc = Table(
    "series_networks_assoc",
    Base.metadata,
    Column("series_id", ForeignKey("series.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "network_id",
        ForeignKey("series_networks.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class SeriesNetworks(Base):
    __tablename__ = "series_networks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    logo_path: Mapped[str | None] = mapped_column(String(255), default=None)
    name: Mapped[str | None] = mapped_column(default=None)
    origin_country: Mapped[str | None] = mapped_column(String(64), default=None)

    # relationships
    series: Mapped[list["Series"]] = relationship(
        secondary=series_networks_assoc,
        back_populates="networks",
        init=False,
        repr=False,
    )


series_companies_assoc = Table(
    "series_companies_assoc",
    Base.metadata,
    Column("series_id", ForeignKey("series.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "company_id",
        ForeignKey("series_production_companies.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class SeriesProductionCompanies(Base):
    __tablename__ = "series_production_companies"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str | None] = mapped_column(default=None)
    origin_country: Mapped[str | None] = mapped_column(String(255), default=None)
    logo_path: Mapped[str | None] = mapped_column(String(255), default=None)

    # relationships
    series: Mapped[list["Series"]] = relationship(
        secondary=series_companies_assoc,
        back_populates="production_companies",
        init=False,
        repr=False,
    )


series_countries_assoc = Table(
    "series_countries_assoc",
    Base.metadata,
    Column("series_id", ForeignKey("series.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "country_id",
        ForeignKey("series_production_countries.iso_3166_1", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class SeriesProductionCountries(Base):
    __tablename__ = "series_production_countries"

    iso_3166_1: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str | None] = mapped_column(default=None)

    # relationships
    series: Mapped[list["Series"]] = relationship(
        secondary=series_countries_assoc,
        back_populates="production_countries",
        init=False,
        repr=False,
    )


class SeriesSeasons(Base):
    __tablename__ = "series_seasons"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    air_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    episode_count: Mapped[int | None] = mapped_column(default=None)
    name: Mapped[str | None] = mapped_column(default=None)
    overview: Mapped[str | None] = mapped_column(default=None)
    poster_path: Mapped[str | None] = mapped_column(String(255), default=None)
    season_number: Mapped[int | None] = mapped_column(default=None)
    vote_average: Mapped[float | None] = mapped_column(default=None)

    # many-to-one relationship
    series_id: Mapped[int | None] = mapped_column(
        ForeignKey("series.id", ondelete="CASCADE"), init=False
    )
    series: Mapped["Series"] = relationship(
        back_populates="seasons", init=False, repr=False
    )


series_languages_assoc = Table(
    "series_languages_assoc",
    Base.metadata,
    Column("series_id", ForeignKey("series.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "language_id",
        ForeignKey("series_spoken_languages.iso_639_1", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class SeriesSpokenLanguages(Base):
    __tablename__ = "series_spoken_languages"

    iso_639_1: Mapped[str] = mapped_column(primary_key=True)
    english_name: Mapped[str | None] = mapped_column(String(255), default=None)
    name: Mapped[str | None] = mapped_column(String(255), default=None)

    # relationships
    series: Mapped[list["Series"]] = relationship(
        secondary=series_languages_assoc,
        back_populates="spoken_languages",
        init=False,
        repr=False,
    )


class SeriesAlternativeTitles(Base):
    __tablename__ = "series_alternative_titles"

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True, init=False
    )
    iso_3166_1: Mapped[str | None] = mapped_column(default=None)
    title: Mapped[str | None] = mapped_column(default=None)
    type: Mapped[str | None] = mapped_column(default=None)

    # relationships
    series_id: Mapped[int | None] = mapped_column(
        ForeignKey("series.id", ondelete="CASCADE"),
        default=None,
    )
    series: Mapped["Series | None"] = relationship(
        back_populates="alternative_titles", default=None, repr=False
    )


class SeriesCastMembers(Base):
    __tablename__ = "series_cast_members"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    adult: Mapped[bool | None] = mapped_column(default=None)
    gender: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    cast_id: Mapped[int | None] = mapped_column(default=None)
    name: Mapped[str | None] = mapped_column(String(255), default=None)
    original_name: Mapped[str | None] = mapped_column(String(255), default=None)
    known_for_department: Mapped[str | None] = mapped_column(String(255), default=None)
    popularity: Mapped[float | None] = mapped_column(default=None)
    profile_path: Mapped[str | None] = mapped_column(String(255), default=None)

    # relationships
    series_roles: Mapped[list["SeriesCastRole"]] = relationship(
        back_populates="cast_member", init=False, default_factory=list, repr=False
    )
    series: Mapped[list["Series"]] = relationship(
        secondary="series_cast_assoc",
        viewonly=True,
        init=False,
        default_factory=list,
        repr=False,
    )


class SeriesCastRole(Base):
    """A person's role in one series."""

    __tablename__ = "series_cast_assoc"

    series_id: Mapped[int] = mapped_column(
        ForeignKey("series.id", ondelete="CASCADE"), primary_key=True
    )
    cast_id: Mapped[int] = mapped_column(
        ForeignKey("series_cast_members.id", ondelete="CASCADE"), primary_key=True
    )
    character: Mapped[str | None] = mapped_column(default=None)
    cast_order: Mapped[int | None] = mapped_column(SmallInteger, default=None)

    series: Mapped["Series"] = relationship(
        back_populates="cast_roles", init=False, repr=False
    )
    cast_member: Mapped[SeriesCastMembers] = relationship(
        back_populates="series_roles", init=False, repr=False
    )


class SeriesExternalIDs(Base):
    __tablename__ = "series_external_ids"

    series_id: Mapped[int] = mapped_column(
        ForeignKey("series.id", ondelete="CASCADE"), primary_key=True
    )
    imdb_id: Mapped[str | None] = mapped_column(String(255), default=None)
    wikidata_id: Mapped[str | None] = mapped_column(String(255), default=None)
    facebook_id: Mapped[str | None] = mapped_column(String(255), default=None)
    instagram_id: Mapped[str | None] = mapped_column(String(255), default=None)
    twitter_id: Mapped[str | None] = mapped_column(String(255), default=None)

    # relationships
    series: Mapped["Series"] = relationship(
        back_populates="external_ids", uselist=False, init=False, repr=False
    )


series_keywords_assoc = Table(
    "series_keywords_assoc",
    Base.metadata,
    Column("series_id", ForeignKey("series.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "id", ForeignKey("series_keywords.id", ondelete="CASCADE"), primary_key=True
    ),
)


class SeriesKeywords(Base):
    __tablename__ = "series_keywords"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str | None] = mapped_column(String(255), default=None)

    # relationships
    series: Mapped[list["Series"]] = relationship(
        secondary=series_keywords_assoc,
        back_populates="keywords",
        init=False,
        default_factory=list,
        repr=False,
    )


class SeriesVideos(Base):
    __tablename__ = "series_videos"

    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    iso_639_1: Mapped[str | None] = mapped_column(default=None)
    iso_3166_1: Mapped[str | None] = mapped_column(default=None)
    name: Mapped[str | None] = mapped_column(default=None)
    key: Mapped[str | None] = mapped_column(String(255), default=None)
    site: Mapped[str | None] = mapped_column(String(255), default=None)
    size: Mapped[int | None] = mapped_column(default=None)
    type: Mapped[str | None] = mapped_column(String(255), default=None)
    official: Mapped[bool | None] = mapped_column(default=None)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    # relationships
    series_id: Mapped[int] = mapped_column(
        ForeignKey("series.id", ondelete="CASCADE"), init=False, nullable=True
    )
    series: Mapped["Series"] = relationship(
        back_populates="videos", init=False, repr=False
    )


class SeriesEpisodeGroupParts(Base):
    """One part of an episode group (a "season" of that ordering), with its
    episode range in TMDB's default numbering."""

    __tablename__ = "series_episode_group_parts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str | None] = mapped_column(default=None)
    part_order: Mapped[int | None] = mapped_column(default=None)
    locked: Mapped[bool | None] = mapped_column(default=None)
    episode_count: Mapped[int | None] = mapped_column(default=None)
    first_season_number: Mapped[int | None] = mapped_column(default=None)
    first_episode_number: Mapped[int | None] = mapped_column(default=None)
    last_season_number: Mapped[int | None] = mapped_column(default=None)
    last_episode_number: Mapped[int | None] = mapped_column(default=None)
    air_date: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    # many-to-one relationship
    group_id: Mapped[str | None] = mapped_column(
        ForeignKey("series_episode_groups.id", ondelete="CASCADE"), init=False
    )
    group: Mapped["SeriesEpisodeGroups"] = relationship(
        back_populates="parts", init=False, repr=False
    )


class SeriesEpisodeGroups(Base):
    """A TMDB episode group: another ordering of a series' episodes (DVD,
    production, story arcs, seasons as releases number them, ...)."""

    __tablename__ = "series_episode_groups"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str | None] = mapped_column(default=None)
    description: Mapped[str | None] = mapped_column(default=None)
    # TMDB's group type: 1 original air date, 2 absolute, 3 DVD, 4 digital,
    # 5 story arc, 6 production, 7 TV.
    type: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    episode_count: Mapped[int | None] = mapped_column(default=None)
    group_count: Mapped[int | None] = mapped_column(default=None)
    network_id: Mapped[int | None] = mapped_column(BigInteger, default=None)

    # many-to-one relationship
    series_id: Mapped[int | None] = mapped_column(
        ForeignKey("series.id", ondelete="CASCADE"), init=False
    )
    series: Mapped["Series"] = relationship(
        back_populates="episode_groups", init=False, repr=False
    )
    parts: Mapped[list[SeriesEpisodeGroupParts]] = relationship(
        back_populates="group", cascade="all, delete-orphan", default_factory=list
    )


class Series(Base):
    __tablename__ = "series"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    backdrop_path: Mapped[str | None] = mapped_column(String(255), default=None)
    first_air_date: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    homepage: Mapped[str | None] = mapped_column(default=None)
    imdb_id: Mapped[str | None] = mapped_column(String(12), default=None)
    in_production: Mapped[bool | None] = mapped_column(default=None)
    last_air_date: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    name: Mapped[str | None] = mapped_column(default=None)
    number_of_episodes: Mapped[int | None] = mapped_column(default=None)
    number_of_seasons: Mapped[int | None] = mapped_column(default=None)
    origin_country: Mapped[str | None] = mapped_column(String(64), default=None)
    original_language: Mapped[str | None] = mapped_column(String(64), default=None)
    original_name: Mapped[str | None] = mapped_column(default=None)
    overview: Mapped[str | None] = mapped_column(default=None)
    popularity: Mapped[float | None] = mapped_column(default=None)
    poster_path: Mapped[str | None] = mapped_column(String(255), default=None)
    status: Mapped[str | None] = mapped_column(default=None)
    tagline: Mapped[str | None] = mapped_column(default=None)
    type: Mapped[str | None] = mapped_column(default=None)
    vote_average: Mapped[float | None] = mapped_column(default=None)
    vote_count: Mapped[int | None] = mapped_column(BigInteger, default=None)

    __table_args__ = (
        Index(
            "ix_series_tmdb_search_name",
            func.tmdb_normalize_title(name).label("search_name"),
            postgresql_using="gin",
            postgresql_ops={"search_name": "public.gin_trgm_ops"},
        ),
    )

    created_by: Mapped[list[SeriesCreatedBy]] = relationship(
        secondary=series_created_by_assoc,
        back_populates="series",
        default_factory=list,
    )
    genres: Mapped[list[SeriesGenres]] = relationship(
        secondary=series_genres_assoc,
        back_populates="series",
        default_factory=list,
    )
    last_episode_to_air_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "series_last_episode_to_air.id",
            deferrable=True,
            initially="DEFERRED",
        ),
        init=False,
        default=None,
    )
    last_episode_to_air: Mapped[SeriesLastEpisodeToAir | None] = relationship(
        back_populates="series",
        default=None,
        uselist=False,
    )
    next_episode_to_air_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "series_next_episode_to_air.id",
            deferrable=True,
            initially="DEFERRED",
        ),
        init=False,
    )
    next_episode_to_air: Mapped[SeriesNextEpisodeToAir | None] = relationship(
        back_populates="series",
        default=None,
        uselist=False,
    )
    networks: Mapped[list[SeriesNetworks]] = relationship(
        secondary=series_networks_assoc, back_populates="series", default_factory=list
    )
    production_companies: Mapped[list[SeriesProductionCompanies]] = relationship(
        secondary=series_companies_assoc, back_populates="series", default_factory=list
    )
    production_countries: Mapped[list[SeriesProductionCountries]] = relationship(
        secondary=series_countries_assoc, back_populates="series", default_factory=list
    )
    seasons: Mapped[list["SeriesSeasons"]] = relationship(
        back_populates="series", default_factory=list, cascade="all, delete-orphan"
    )
    spoken_languages: Mapped[list[SeriesSpokenLanguages]] = relationship(
        secondary=series_languages_assoc, back_populates="series", default_factory=list
    )
    alternative_titles: Mapped[list[SeriesAlternativeTitles]] = relationship(
        back_populates="series", cascade="all, delete-orphan", default_factory=list
    )
    cast_roles: Mapped[list[SeriesCastRole]] = relationship(
        back_populates="series", cascade="all, delete-orphan", default_factory=list
    )
    cast_members: Mapped[list[SeriesCastMembers]] = relationship(
        secondary="series_cast_assoc",
        viewonly=True,
        init=False,
        default_factory=list,
    )
    external_ids: Mapped[SeriesExternalIDs | None] = relationship(
        back_populates="series", uselist=False, default=None
    )
    keywords: Mapped[list[SeriesKeywords]] = relationship(
        secondary=series_keywords_assoc, back_populates="series", default_factory=list
    )
    videos: Mapped[list[SeriesVideos]] = relationship(
        back_populates="series", default_factory=list, cascade="all, delete-orphan"
    )
    episode_groups: Mapped[list[SeriesEpisodeGroups]] = relationship(
        back_populates="series", default_factory=list, cascade="all, delete-orphan"
    )
