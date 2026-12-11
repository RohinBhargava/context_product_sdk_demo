from baseline.bureau import router
from baseline.controls import Controls
from context_sdk.api import make_app

app = make_app("baseline", Controls())
app.include_router(router)
