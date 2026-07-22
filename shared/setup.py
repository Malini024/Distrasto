from setuptools import setup, find_packages

setup(
    name="trade-settlement-shared",
    version="0.1.0",
    packages=find_packages(include=["shared", "shared.*"]),
    install_requires=[
        "aiokafka>=0.10.0",
        "pyjwt>=2.8.0",
        "pydantic>=2.5.0",
        "tenacity>=8.2.0",
    ],
)
