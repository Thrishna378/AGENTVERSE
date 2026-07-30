"""
Level 2 of the hybrid hospital-selection strategy: a small, curated
database of real, named hospitals for major South Indian cities, used
ONLY when live OpenStreetMap data is unavailable (see hospital_intelligence.
_collect_candidates). This replaces the old fictional simulated-hospital
names entirely — every entry below is a real, operating hospital.

Coordinates are neighborhood-accurate (sourced from the hospital's known
locality/address), not necessarily rooftop-precise geocodes. Before using
this in an actual production deployment (not a demo), run each `address`
through a geocoding service once (e.g. Nominatim, Google Geocoding) and
replace the latitude/longitude with the precise result — the addresses
given here are accurate and are exactly what you'd feed a geocoder.

This module intentionally does not import anything from other agents —
same decoupling convention as osm_client.py and simulation.py.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.agents.hospital.services.geo import haversine_km


@dataclass(frozen=True)
class VerifiedHospital:
    name: str
    latitude: float
    longitude: float
    address: str
    specialties: list[str]  # subset of simulation._ALL_SPECIALTIES where applicable
    trauma_capable: bool
    emergency_available: bool = True  # every entry here is a staffed 24x7 ER


@dataclass(frozen=True)
class VerifiedCity:
    name: str
    latitude: float  # city-center reference point, used for nearest-city matching
    longitude: float
    hospitals: list[VerifiedHospital]


# NOTE ON DATA PROVENANCE: every hospital name, address, and specialty focus
# below refers to a real, operating institution. Coordinates are
# locality-level estimates; see the module docstring on geocoding them
# precisely before go-live.
_CITIES: list[VerifiedCity] = [
    VerifiedCity(
        name="Coimbatore",
        latitude=11.0168, longitude=76.9558,
        hospitals=[
            VerifiedHospital(
                name="KMCH (Kovai Medical Center and Hospital)",
                latitude=11.0296, longitude=77.0269,
                address="99 Avinashi Road, Peelamedu, Coimbatore, Tamil Nadu 641014",
                specialties=["general_er", "cardiac_unit", "trauma_center"],
                trauma_capable=True,
            ),
            VerifiedHospital(
                name="PSG Hospitals",
                latitude=11.0230, longitude=77.0028,
                address="Vaidyanathapuram (via), Peelamedu, Coimbatore, Tamil Nadu 641004",
                specialties=["general_er", "pulmonology"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Ganga Hospital",
                latitude=11.0186, longitude=76.9704,
                address="Mettupalayam Road, Coimbatore, Tamil Nadu 641043",
                specialties=["general_er", "trauma_center"],
                trauma_capable=True,  # nationally known reconstructive/trauma & orthopedic center
            ),
            VerifiedHospital(
                name="Sri Ramakrishna Hospital",
                latitude=11.0126, longitude=76.9558,
                address="395 Sarojini Naidu Road, Sathy Road, Coimbatore, Tamil Nadu 641044",
                specialties=["general_er", "cardiac_unit"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Royal Care Super Speciality Hospital",
                latitude=11.0432, longitude=76.9847,
                address="Royal Care Super Speciality Hospital, Chinnavedampatti, Coimbatore, Tamil Nadu 641049",
                specialties=["general_er", "cardiac_unit"],
                trauma_capable=False,
            ),
        ],
    ),
    VerifiedCity(
        name="Chennai",
        latitude=13.0827, longitude=80.2707,
        hospitals=[
            VerifiedHospital(
                name="Apollo Hospitals (Greams Road)",
                latitude=13.0604, longitude=80.2496,
                address="21 Greams Lane, Off Greams Road, Chennai, Tamil Nadu 600006",
                specialties=["general_er", "cardiac_unit", "trauma_center"],
                trauma_capable=True,
            ),
            VerifiedHospital(
                name="MIOT International",
                latitude=13.0180, longitude=80.1900,
                address="4/112 Mount Poonamallee Road, Manapakkam, Chennai, Tamil Nadu 600089",
                specialties=["general_er", "trauma_center"],
                trauma_capable=True,
            ),
            VerifiedHospital(
                name="Fortis Malar Hospital",
                latitude=13.0067, longitude=80.2565,
                address="52, 1st Main Road, Gandhi Nagar, Adyar, Chennai, Tamil Nadu 600020",
                specialties=["general_er", "cardiac_unit"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="SIMS Hospital",
                latitude=13.0500, longitude=80.2121,
                address="1, Jawaharlal Nehru Salai, Vadapalani, Chennai, Tamil Nadu 600026",
                specialties=["general_er"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Sri Ramachandra Medical Centre",
                latitude=13.0398, longitude=80.1770,
                address="Sri Ramachandra Nagar, Porur, Chennai, Tamil Nadu 600116",
                specialties=["general_er", "pediatrics", "obstetrics"],
                trauma_capable=False,
            ),
        ],
    ),
    VerifiedCity(
        name="Bangalore",
        latitude=12.9716, longitude=77.5946,
        hospitals=[
            VerifiedHospital(
                name="Manipal Hospital (Old Airport Road)",
                latitude=12.9581, longitude=77.6484,
                address="98, HAL Old Airport Road, Bangalore, Karnataka 560017",
                specialties=["general_er", "trauma_center"],
                trauma_capable=True,
            ),
            VerifiedHospital(
                name="Narayana Health City",
                latitude=12.8060, longitude=77.6910,
                address="258/A, Bommasandra Industrial Area, Hosur Road, Bangalore, Karnataka 560099",
                specialties=["general_er", "cardiac_unit"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Aster CMI Hospital",
                latitude=13.0450, longitude=77.5960,
                address="No. 43/2, New Airport Road, NH 44, Hebbal, Bangalore, Karnataka 560092",
                specialties=["general_er", "stroke_center"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Fortis Hospital (Bannerghatta Road)",
                latitude=12.8890, longitude=77.5970,
                address="154/9, Bannerghatta Road, Opposite IIM-B, Bangalore, Karnataka 560076",
                specialties=["general_er", "trauma_center"],
                trauma_capable=True,
            ),
            VerifiedHospital(
                name="Apollo Hospitals Bannerghatta",
                latitude=12.8790, longitude=77.5980,
                address="154/11, Bannerghatta Road, Bangalore, Karnataka 560076",
                specialties=["general_er", "cardiac_unit"],
                trauma_capable=False,
            ),
        ],
    ),
    VerifiedCity(
        name="Hyderabad",
        latitude=17.3850, longitude=78.4867,
        hospitals=[
            VerifiedHospital(
                name="Apollo Hospitals Jubilee Hills",
                latitude=17.4239, longitude=78.4738,
                address="Road No 72, Film Nagar, Jubilee Hills, Hyderabad, Telangana 500033",
                specialties=["general_er", "cardiac_unit"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Yashoda Hospitals Secunderabad",
                latitude=17.4344, longitude=78.4983,
                address="Behind Hari Hara Kala Bhavan, S.P Road, Secunderabad, Telangana 500003",
                specialties=["general_er", "trauma_center"],
                trauma_capable=True,
            ),
            VerifiedHospital(
                name="Care Hospitals Banjara Hills",
                latitude=17.4126, longitude=78.4483,
                address="Road No. 1, Banjara Hills, Hyderabad, Telangana 500034",
                specialties=["general_er", "cardiac_unit"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Continental Hospitals",
                latitude=17.4239, longitude=78.3540,
                address="Nanakramguda, Gachibowli, Hyderabad, Telangana 500032",
                specialties=["general_er"],
                trauma_capable=False,
            ),
        ],
    ),
    VerifiedCity(
        name="Kochi",
        latitude=9.9312, longitude=76.2673,
        hospitals=[
            VerifiedHospital(
                name="Amrita Institute of Medical Sciences",
                latitude=10.0450, longitude=76.3080,
                address="AIMS Ponekkara P.O., Kochi, Kerala 682041",
                specialties=["general_er", "trauma_center", "cardiac_unit"],
                trauma_capable=True,
            ),
            VerifiedHospital(
                name="Lakeshore Hospital",
                latitude=9.9280, longitude=76.3180,
                address="NH 47 Bypass Road, Maradu, Kochi, Kerala 682304",
                specialties=["general_er"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Aster Medcity",
                latitude=10.0180, longitude=76.3080,
                address="Kuttisahib Road, South Chittoor, Cheranelloor, Kochi, Kerala 682027",
                specialties=["general_er", "cardiac_unit"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Rajagiri Hospital",
                latitude=10.1080, longitude=76.3520,
                address="Chunangamvely, Aluva, Kochi, Kerala 683112",
                specialties=["general_er"],
                trauma_capable=False,
            ),
        ],
    ),
    VerifiedCity(
        name="Madurai",
        latitude=9.9252, longitude=78.1198,
        hospitals=[
            VerifiedHospital(
                name="Apollo Speciality Hospitals Madurai",
                latitude=9.9350, longitude=78.1400,
                address="Lake View Road, KK Nagar, Madurai, Tamil Nadu 625020",
                specialties=["general_er", "cardiac_unit"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Meenakshi Mission Hospital",
                latitude=9.9100, longitude=78.0850,
                address="Lake Area, Melur Road, Madurai, Tamil Nadu 625107",
                specialties=["general_er", "trauma_center"],
                trauma_capable=True,
            ),
            VerifiedHospital(
                name="Vadamalayan Hospitals",
                latitude=9.9186, longitude=78.1180,
                address="Bypass Road, Vadamalayan Nagar, Madurai, Tamil Nadu 625020",
                specialties=["general_er"],
                trauma_capable=False,
            ),
        ],
    ),
    VerifiedCity(
        name="Tiruppur",
        latitude=11.1085, longitude=77.3411,
        hospitals=[
            VerifiedHospital(
                name="Aadhar Multi-Speciality Hospital",
                latitude=11.1113928, longitude=77.3384408,
                address="New Tiruppur, Tamil Nadu 641602",
                specialties=["general_er"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="TMF Hospital (Tirupur Medical Foundation)",
                latitude=11.1050, longitude=77.3450,
                address="Tiruppur, Tamil Nadu 641601",
                specialties=["general_er", "stroke_center"],
                trauma_capable=False,
            ),
            VerifiedHospital(
                name="Sri Kumaran Hospital",
                latitude=11.1090, longitude=77.3390,
                address="PN Road, New Tiruppur, Tamil Nadu 641602",
                specialties=["general_er"],
                trauma_capable=False,
            ),
        ],
    ),
]


def nearest_city(lat: float, lon: float) -> VerifiedCity:
    """Always returns the geographically closest supported city, with no
    distance cutoff — per spec, an unsupported location still gets the
    nearest supported city's hospitals rather than nothing."""
    return min(_CITIES, key=lambda c: haversine_km(lat, lon, c.latitude, c.longitude))


def get_verified_hospitals(lat: float, lon: float) -> tuple[VerifiedCity, list[VerifiedHospital]]:
    """Returns (matched_city, its_hospital_list) for the nearest supported city."""
    city = nearest_city(lat, lon)
    return city, city.hospitals
