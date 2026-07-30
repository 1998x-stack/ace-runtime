from setuptools import setup, find_packages

setup(
    name="ace-runtime",
    version="0.1.0",
    packages=find_packages(),
    install_requires=["pydantic>=2.0", "click>=8.0"],
    extras_require={
        "anthropic": ["anthropic>=0.40"],
        "embeddings": ["sentence-transformers>=2.2"],
        "all": ["anthropic>=0.40", "sentence-transformers>=2.2", "pytest>=7.0"],
    },
    entry_points={
        "console_scripts": ["ace=ace_runtime.cli:cli"],
    },
    python_requires=">=3.10",
)