# Customer Satisfaction Survey Bot

A LiveKit-powered voice agent that conducts customer satisfaction surveys and generates detailed JSON reports.

## Features

- **Real-time Voice Interaction**: Natural conversation flow using speech-to-text and text-to-speech
- **Structured Survey Flow**: Predefined questions covering post-purchase experience, service quality, and product feedback
- **Sentiment Analysis**: Automatic analysis of customer responses
- **Dynamic Follow-ups**: Context-aware follow-up questions based on responses
- **JSON Report Generation**: Comprehensive reports with insights, recommendations, and risk indicators
- **Multilingual Support**: Built-in support for multiple languages

## Survey Questions

The bot conducts an 8-question survey covering:

1. **Welcome & Confirmation**: Introduction and readiness check
2. **Purchase Experience**: Product quality assessment
3. **Delivery Satisfaction**: Shipping and packaging feedback
4. **Service Quality**: Customer service interactions (optional)
5. **Product Features**: Feature satisfaction and suggestions
6. **Value Assessment**: Price-to-value perception
7. **Recommendation Likelihood**: Net Promoter Score (NPS)
8. **Open Feedback**: Additional comments and suggestions

## Installation

1. Install dependencies:
```bash
uv sync
```

2. Set up environment variables in `.env.local`:
```env
OPENAI_API_KEY=your_openai_api_key
LIVEKIT_API_KEY=your_livekit_api_key
LIVEKIT_API_SECRET=your_livekit_api_secret
LIVEKIT_WS_URL=your_livekit_websocket_url
```

## Usage

### Running the Survey Bot

```bash
python agent.py
```

The bot will start and wait for participants to join the LiveKit room.

### Example Output

The bot generates detailed JSON reports with:

```json
{
  "survey_metadata": {
    "survey_type": "Customer Satisfaction Survey",
    "participant_id": "customer_20240115_103000",
    "start_time": "2024-01-15T10:30:00",
    "end_time": "2024-01-15T10:38:30",
    "duration_minutes": 8.5,
    "completion_rate": 100.0,
    "total_questions": 8,
    "completed_questions": 8
  },
  "satisfaction_scores": {
    "purchase_experience": 0.8,
    "delivery_satisfaction": 0.9,
    "product_features": 0.85,
    "value_assessment": 0.75
  },
  "nps_score": 9,
  "key_themes": ["quality", "delivery", "features"],
  "pain_points": [],
  "improvement_suggestions": ["Add more color options"],
  "sentiment_analysis": {
    "overall_sentiment": "positive",
    "positive_responses": 6,
    "negative_responses": 0,
    "neutral_responses": 2
  },
  "recommendations": [
    "Continue current product quality standards",
    "Maintain delivery performance"
  ],
  "risk_indicators": []
}
```

## Architecture

### Core Components

- **SurveyAgent**: Main agent class that manages the survey conversation
- **SurveyFlow**: Manages question flow and logic
- **ResponseProcessor**: Processes and analyzes customer responses
- **SurveyReport**: Generates comprehensive JSON reports
- **SurveyState**: Tracks survey progress and data

### Key Features

- **Sentiment Analysis**: Uses keyword-based sentiment scoring
- **Dynamic Follow-ups**: Generates contextual follow-up questions
- **Report Generation**: Creates detailed JSON reports with insights
- **Risk Assessment**: Identifies potential customer churn risks
- **Theme Extraction**: Identifies key topics from responses

## Customization

### Adding New Questions

Modify the `SurveyFlow` class to add new questions:

```python
{
    "id": "custom_question",
    "text": "Your custom question here?",
    "type": "rating",
    "required": True,
    "follow_up": "Optional follow-up question"
}
```

### Modifying Sentiment Analysis

Update the `ResponseProcessor` class to customize sentiment analysis:

```python
self.sentiment_keywords = {
    "positive": ["excellent", "great", "amazing"],
    "negative": ["terrible", "awful", "horrible"],
    "neutral": ["okay", "fine", "average"]
}
```

### Custom Report Generation

Extend the `SurveyReport` class to add custom metrics and insights.

## Example Simulation

Run the example simulation to see how the bot works:

```bash
python example_usage.py
```

This will simulate a complete survey interaction and generate a sample report.

## Requirements

- Python 3.12+
- LiveKit Agents
- OpenAI API access
- LiveKit server/cloud account

## License

This project is part of the LiveKit Voice Agent ecosystem.
