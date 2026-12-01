from setuptools import find_namespace_packages, setup

setup(
    name="cli-anything-prototype-design",
    version="1.4.0",
    packages=find_namespace_packages(include=["cli_anything.*"]),
    include_package_data=True,
    package_data={
        "cli_anything.prototype_design": ["skills/*.md", "utils/*.mjs"],
    },
    install_requires=[
        "click>=8.0.0",
        "prompt-toolkit>=3.0.0",
    ],
    entry_points={
        "console_scripts": [
            "cli-anything-prototype-design=cli_anything.prototype_design.prototype_design_cli:main",
        ],
    },
    python_requires=">=3.10",
)
