from setuptools import find_packages, setup

package_name = 'navtune'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='atharva10764',
    maintainer_email='zadbuke.a@northeastern.edu',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
		'benchmark_runner = navtune.benchmark.runner:main',
		'verifier = navtune.tools.verifier:main',
		'tuning_agent = navtune.agents.tuning_agent:main',
		 'apply_proposal = navtune.tools.apply_proposal:main',
		'verifier_agent = navtune.agents.verifier_agent:main',		
        ],
    },
)
