"""Zippto Night Owl dashboard.   Run:  streamlit run app.py"""
import streamlit as st

from views import (ask_data, city, common, customers, data_quality, demand_forecast, experiment_page, night_day,
                   overview, report, unit_costs)

st.set_page_config(page_title="Zippto Night Owl", page_icon=":material/nightlight:", layout="wide")
common.css()

pages = {
    "Results": [
        st.Page(overview.render, title="Executive overview", icon=":material/dashboard:", default=True),
        st.Page(night_day.render, title="Night vs day", icon=":material/contrast:", url_path="night-vs-day"),
        st.Page(city.render, title="City performance", icon=":material/location_city:", url_path="cities"),
        st.Page(unit_costs.render, title="Unit economics", icon=":material/payments:", url_path="unit-economics"),
    ],
    "Customers and test": [
        st.Page(customers.render, title="Customer behaviour", icon=":material/group:", url_path="customers"),
        st.Page(experiment_page.render, title="Experiment analysis", icon=":material/science:", url_path="experiment"),
        st.Page(demand_forecast.render, title="Demand forecast", icon=":material/trending_up:", url_path="forecast"),
    ],
    "Evidence": [
        st.Page(data_quality.render, title="Data quality", icon=":material/fact_check:", url_path="data-quality"),
        st.Page(ask_data.render, title="Ask the data", icon=":material/chat:", url_path="ask"),
        st.Page(report.render, title="Business report", icon=":material/description:", url_path="report"),
    ],
}
st.logo(str(common.ROOT / "assets" / "logo.svg"), size="large", icon_image=str(common.ROOT / "assets" / "icon.svg"))
page = st.navigation(pages)
common.sidebar_filters()
page.run()
