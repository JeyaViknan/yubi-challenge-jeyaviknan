from hypothesis import settings

# Derandomised so the default suite is reproducible run to run (and in CI).
settings.register_profile("default", derandomize=True, deadline=None, max_examples=60)
settings.load_profile("default")
