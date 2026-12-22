from django.urls import path
from .views import assistant as assistant_views
from .views.proposals import apply_proposal
urlpatterns = [
    path('business-tables/apply-proposal/', apply_proposal),
    path('assistant/status/', assistant_views.status, name='pipecloud-assistant-status'),
    path('assistant/chat/', assistant_views.chat, name='pipecloud-assistant-chat'),
    path('assistant/document/', assistant_views.document, name='pipecloud-assistant-document'),
    path('assistant/conversations/', assistant_views.conversations, name='pipecloud-assistant-conversations'),
    path('assistant/balance/', assistant_views.balance, name='pipecloud-assistant-balance'),
]
