import { Component } from "react";
import { LANG_KEY } from "../api";

// Si un écran plante, on l'explique et on propose de recharger, au lieu de laisser une page blanche.
export default class SafetyNet extends Component {
  state = { broken: false };
  static getDerivedStateFromError() { return { broken: true }; }
  componentDidUpdate(before) {
    if (this.state.broken && before.place !== this.props.place) this.setState({ broken: false }); // un autre écran peut marcher
  }
  render() {
    if (!this.state.broken) return this.props.children;
    const en = localStorage.getItem(LANG_KEY) === "en";
    return (
      <div role="alert">
        <h1>{en ? "This page could not be shown" : "Cette page n'a pas pu s'afficher"}</h1>
        <p className="lead">{en ? "Your data is safe. Reload the page to continue." : "Tes données sont intactes. Recharge la page pour continuer."}</p>
        <div className="actions after"><button type="button" className="primary" onClick={() => window.location.reload()}>{en ? "Reload the page" : "Recharger la page"}</button></div>
      </div>
    );
  }
}
